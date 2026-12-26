"""Rule 30: what arrives from outside is checked before it's used. A change that isn't whole, names
a dependency in another form, or a version that isn't a release version, is refused and records
nothing. So is a switch of a house rule that isn't whole, or whose reason can't be kept."""

import pytest

from sds.instance.web.wire import MOST_REASON_BYTES
from tests.instance.web.parts.conftest import DEPENDENCY, directive, limit, refused, switched

NOT_WHOLE = {
    "a choice that isn't one": limit(answer="approve"),
    "no choice": limit(answer=None),
    "no count": limit() | {"changes": None},
    "a count that's text": limit() | {"changes": "0"},
    "a count that's true or false": limit(changes=False),
    "a count below none": limit(changes=-1),
    "a count no record holds": limit(changes=10**12),
    "a member that isn't text": limit(member=7),
    "a blank member": directive(member=" "),
    "a kind that isn't text": directive(directive=["a kind"]),
    "a dependency that isn't text": limit(version_limit=7),
    "a directive with a version": directive(below="8.0.0"),
    "both kinds in one": directive() | limit(),
    "a field no path takes": limit(by="someone"),
    "a removal with a version": limit(None) | {"below": "8.0.0"},
    "a limit with no version": {key: value for key, value in limit().items() if key != "below"},
}


@pytest.mark.parametrize("body", NOT_WHOLE.values(), ids=NOT_WHOLE)
def test_rule_30_a_change_that_isnt_whole_is_refused_and_records_nothing(send, member_record, body):
    assert send(body) == refused("NOT_AN_ANSWER")
    assert member_record.changes() == []


@pytest.mark.parametrize(
    "name", ["", " ", "../dep", "dep name", ".dep", "@scope/", "dep/other", "a" * 215, "dep\x00"]
)
def test_rule_30_a_dependencys_name_of_another_shape_is_refused(send, member_record, name):
    for body in (limit(version_limit=name), limit(None, version_limit=name)):
        assert send(body) == refused("NOT_A_DEPENDENCY")
    assert member_record.changes() == []


@pytest.mark.parametrize("below", ["", "8", "8.0", "v8.0.0", "8.0.0-rc.1", "8.0.0+b", "^8.0.0", 8])
def test_rule_30_a_version_that_isnt_a_release_version_is_refused(send, member_record, below):
    assert send(limit(below)) == refused("NOT_A_RELEASE_VERSION")
    assert member_record.changes() == []


def test_rule_30_text_the_record_cant_keep_is_refused(send, member_record):
    for body in (limit(member="member\x00"), limit(member="m" * 600), limit("9" * 600 + ".0.0")):
        assert send(body) == refused("CANT_BE_KEPT")
    assert member_record.changes() == []


def test_rule_30_a_secrets_shape_or_the_login_token_is_refused_and_not_kept(
    send, member_record, token
):
    """Each has a dependency's shape too."""
    shaped = "ghp_" + "".join(chr(ord("a") + (n * 7) % 26) for n in range(36))
    for name in (shaped, token.reveal()):
        assert send(limit(version_limit=name)) == refused("A_SECRET")
    assert member_record.changes() == []


def test_rule_30_an_approval_or_acceptance_is_told_apart_as_before(send, member_record):
    """A change's fields beside a round, or an onboarding's fingerprint, are no change."""
    assert send(limit() | {"round": 1}) == refused("NOT_AN_ANSWER")
    assert send(limit() | {"fingerprint": "sha256:" + "0" * 64}) == refused("NOT_AN_ANSWER")
    assert DEPENDENCY not in repr(member_record.kept)


SWITCHES_NOT_WHOLE = {
    **{
        f"no {name}": {key: value for key, value in switched().items() if key != name}
        for name in switched()
    },
    "a state that's text": switched() | {"on": "off"},
    "a state that's a number": switched() | {"on": 0},
    "a count that's text": switched() | {"changes": "0"},
    "a count that's true or false": switched(changes=False),
    "a count below none": switched(changes=-1),
    "a count no record holds": switched(changes=10**12),
    "a member that isn't text": switched(member=7),
    "a blank member": switched(member=" "),
    "a blank reason": switched(reason=" \n\t"),
    "an empty reason": switched(reason=""),
    "a reason that isn't text": switched(reason=["why"]),
    "a field no path takes": switched(by="someone"),
}


@pytest.mark.parametrize("body", SWITCHES_NOT_WHOLE.values(), ids=SWITCHES_NOT_WHOLE)
def test_rule_30_a_switch_that_isnt_whole_is_refused_and_records_nothing(
    send_switch, member_record, body
):
    kept = list(member_record.kept)
    assert send_switch(body) == refused("NOT_AN_ANSWER")
    assert member_record.kept == kept


def test_rule_30_a_switch_the_record_cant_keep_is_refused(send_switch, member_record):
    for reason in ("why\x00", "é" * (MOST_REASON_BYTES // 2) + "e"):
        assert send_switch(switched(reason=reason)) == refused("CANT_BE_KEPT")
    assert send_switch(switched(member="m" * 600)) == refused("CANT_BE_KEPT")
    assert member_record.switches() == []


def test_rule_30_a_reason_with_a_secret_or_the_login_token_is_refused_and_not_kept(
    send_switch, member_record, wardens_token
):
    shaped = "ghp_" + "".join(chr(ord("a") + (n * 7) % 26) for n in range(36))
    for held in (shaped, wardens_token.reveal()):
        assert send_switch(switched(reason=f"it's {held}, see")) == refused("A_SECRET")
    assert member_record.switches() == []
