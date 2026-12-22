"""The sign-ins waiting for the login service to send the person back, each sealed for the browser
that began it: a sealed one opens as it was, up to its age limit, and one that was changed, or that
another key sealed, never opens. Each holds fresh randomness, and nothing shows any of it."""

import base64
import re

import pytest

from sds.change_manager.pending_sign_ins import OLDEST_SECONDS, PendingSignIns

# RFC 7636's unreserved characters, 43 to 128 of them, for a PKCE verifier.
VERIFIER = re.compile(r"[A-Za-z0-9\-._~]{43,128}")
# The characters a cookie's value holds with no quotes that base64url uses.
PLAIN = re.compile(r"[A-Za-z0-9_-]+")


def test_a_sealed_sign_in_opens_as_it_was(pending):
    begun = pending.begin()
    assert pending.opened(pending.seal(begun)) == begun


def test_a_sealed_sign_in_is_plain_text_that_fits_a_cookie(pending):
    sealed = pending.seal(pending.begin())
    assert PLAIN.fullmatch(sealed)
    # A browser keeps a cookie of at least 4,096 bytes (RFC 6265 section 6.1).
    assert len(sealed) < 1_024


def test_a_sealed_sign_in_shows_none_of_its_values(pending):
    begun = pending.begin()
    sealed = pending.seal(begun)
    raw = base64.urlsafe_b64decode(sealed + "=" * (-len(sealed) % 4))
    for value in (begun.state, begun.nonce, begun.verifier):
        assert value not in sealed
        assert value.encode() not in raw


def test_a_sealed_sign_in_opens_at_its_age_limit_and_not_past_it(pending, clock):
    begun = pending.begin()
    sealed = pending.seal(begun)
    clock.now += OLDEST_SECONDS
    assert pending.opened(sealed) == begun
    clock.now += 1
    assert pending.opened(sealed) is None


def test_a_sign_in_another_key_sealed_doesnt_open(pending, clock):
    other = PendingSignIns(clock)
    assert pending.opened(other.seal(other.begin())) is None


def test_a_changed_sealed_sign_in_doesnt_open(pending):
    sealed = pending.seal(pending.begin())
    # The last character can hold bits the decoding ignores, so it's left as it is.
    for at in range(len(sealed) - 1):
        changed = sealed[:at] + ("A" if sealed[at] != "A" else "B") + sealed[at + 1 :]
        assert pending.opened(changed) is None, at


@pytest.mark.parametrize("sealed", ["", "x", "made-up", "a.b.c", "=" * 8, "\xe9" * 8, "A" * 5_000])
def test_text_that_isnt_a_sealed_sign_in_doesnt_open(pending, sealed):
    assert pending.opened(sealed) is None


def test_each_sign_in_holds_fresh_randomness(pending):
    begun = [pending.begin() for _ in range(50)]
    values = [value for one in begun for value in (one.state, one.nonce, one.verifier)]
    assert len(set(values)) == len(values)
    for one in begun:
        assert len(one.state) >= 43
        assert len(one.nonce) >= 43
        assert VERIFIER.fullmatch(one.verifier) is not None


def test_no_repr_holds_a_state_nonce_or_verifier(pending):
    begun = pending.begin()
    shown = repr(begun) + str(begun) + repr(pending) + str(pending)
    for value in (begun.state, begun.nonce, begun.verifier):
        assert value not in shown
