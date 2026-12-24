"""The login service's keys are kept for 5 minutes. A token naming a key that isn't kept causes one
fresh fetch, at most once in 30 seconds. A fetch that fails is couldn't check, and is never kept. A
published key of a kind SDS doesn't use is skipped."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from jwt.algorithms import RSAAlgorithm

from sds.identity_and_secrets import published_keys
from sds.identity_and_secrets.login_tokens import Checked, LoginTokenChecker, Refusal
from sds.identity_and_secrets.outbound import Reply
from sds.orchestrator.actors import ActorKind
from tests.identity_and_secrets.conftest import (
    AUDIENCE,
    ISSUER,
    KEYS_ADDRESS,
    LOGIN,
    RSA_KEY_ID,
    WatchedOutbound,
    keys_reply,
)

A_NEW_KEY = "made-up-new-key"
MINUTES_5 = 300


class Ticking:
    """Seconds that a test moves on."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def fetches(outbound):
    """How many times the keys were asked for, a try the guard makes again not counted."""
    return len(outbound.permits)


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    """The time the kept keys' age is counted by."""
    ticking = Ticking()
    monkeypatch.setattr(published_keys, "time", SimpleNamespace(monotonic=ticking))
    return ticking


def with_a_new_key(login_service):
    """What the service publishes once it also signs with the key named `A_NEW_KEY`."""
    published = login_service.published()
    published["keys"].append({**published["keys"][0], "kid": A_NEW_KEY})
    return published


def test_the_keys_are_kept_for_5_minutes_and_never_used_after(
    checker, login_service, keys_sender, outbound, clock
):
    for later in (0, 1, MINUTES_5 - 1):
        clock.now += later
        assert checker.check(login_service.token()).answer is Checked.WHO_IT_IS
    assert fetches(outbound) == 1

    clock.now += 1
    keys_sender.reply = Reply(503, b"")
    assert checker.check(login_service.token()).answer is Checked.COULDNT_CHECK
    assert fetches(outbound) == 2


def test_a_token_naming_a_key_the_service_just_added_is_accepted_after_one_fetch(
    checker, login_service, keys_sender, outbound
):
    checker.check(login_service.token())
    keys_sender.reply = keys_reply(with_a_new_key(login_service))

    assert checker.check(login_service.token(kid=A_NEW_KEY)).answer is Checked.WHO_IT_IS
    assert checker.check(login_service.token()).answer is Checked.WHO_IT_IS
    assert fetches(outbound) == 2


def test_tokens_naming_unknown_keys_cause_one_fetch_in_30_seconds(
    checker, login_service, keys_sender, outbound, clock
):
    checker.check(login_service.token())
    for number in range(50):
        answer = checker.check(login_service.token(kid=f"unknown-{number}"))
        assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE
    assert fetches(outbound) == 2

    clock.now += 29
    checker.check(login_service.token(kid="unknown"))
    assert fetches(outbound) == 2

    clock.now += 1
    keys_sender.reply = keys_reply(with_a_new_key(login_service))
    assert checker.check(login_service.token(kid=A_NEW_KEY)).answer is Checked.WHO_IT_IS
    assert fetches(outbound) == 3


def test_an_unknown_key_that_causes_the_first_fetch_causes_no_second(
    checker, login_service, keys_sender, outbound
):
    for _ in range(3):
        answer = checker.check(login_service.token(kid="unknown"))
        assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE
    assert fetches(outbound) == 1


def test_a_failed_first_fetch_isnt_kept(checker, login_service, keys_sender):
    keys_sender.reply = Reply(503, b"")
    assert checker.check(login_service.token()).answer is Checked.COULDNT_CHECK
    keys_sender.reply = keys_reply(login_service.published())
    assert checker.check(login_service.token()).answer is Checked.WHO_IT_IS


def test_a_failed_fetch_for_an_unknown_key_is_couldnt_check_and_leaves_the_kept_keys(
    checker, login_service, keys_sender, outbound, clock
):
    checker.check(login_service.token())
    keys_sender.reply = OSError("no route to the login service")
    for _ in range(3):
        assert checker.check(login_service.token(kid=A_NEW_KEY)).answer is Checked.COULDNT_CHECK
    assert checker.check(login_service.token()).answer is Checked.WHO_IT_IS
    assert fetches(outbound) == 2

    clock.now += 30
    keys_sender.reply = keys_reply(with_a_new_key(login_service))
    assert checker.check(login_service.token(kid=A_NEW_KEY)).answer is Checked.WHO_IT_IS


def test_a_key_the_service_no_longer_publishes_goes_with_the_next_fetch(
    checker, login_service, keys_sender
):
    checker.check(login_service.token(algorithm="ES256"))
    published = login_service.published()
    keys_sender.reply = keys_reply({"keys": published["keys"][:1]})
    checker.check(login_service.token(kid="unknown"))
    answer = checker.check(login_service.token(algorithm="ES256"))
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE


class CountedLock:
    """A lock that says how many have asked for it."""

    asked = 0

    def __init__(self):
        self.lock = threading.Semaphore()

    def __enter__(self):
        type(self).asked += 1
        self.lock.acquire()

    def __exit__(self, *raised):
        self.lock.release()


@pytest.mark.parametrize(
    ("reply", "answer"), [(None, Checked.WHO_IT_IS), (Reply(503, b""), Checked.COULDNT_CHECK)]
)
def test_checks_at_once_share_one_fetch(login_service, keys_sender, monkeypatch, reply, answer):
    monkeypatch.setattr(CountedLock, "asked", 0)
    counted = SimpleNamespace(Lock=CountedLock)
    monkeypatch.setattr(published_keys, "threading", counted)

    def answers_once_all_have_asked(*_args, **_kwargs):
        deadline = time.monotonic() + 20
        while CountedLock.asked < 5 and time.monotonic() < deadline:
            time.sleep(0.005)
        return reply or keys_sender.reply

    outbound = WatchedOutbound(answers_once_all_have_asked)
    checker = LoginTokenChecker(
        issuer=ISSUER,
        keys_address=KEYS_ADDRESS,
        audience=AUDIENCE,
        login=LOGIN,
        person=ActorKind.PERSON_AT_THE_CLIENT,
        outbound=outbound,
    )
    with ThreadPoolExecutor(5) as at_once:
        answers = list(at_once.map(checker.check, [login_service.token()] * 5))
    assert [each.answer for each in answers] == [answer] * 5
    assert fetches(outbound) == 1


def skipped(login_service):
    rsa_key, ec_key = login_service.published()["keys"]
    return {
        "a shared-secret key": {"kty": "oct", "kid": "other", "k": "bWFkZS11cA"},
        "another key type": {"kty": "OKP", "crv": "Ed25519", "x": "bWFkZS11cA"},
        "another curve": {**ec_key, "kid": "other", "crv": "P-384"},
        "a key for encryption": {**rsa_key, "kid": "other", "use": "enc", "alg": "RSA-OAEP"},
        "another algorithm": {**rsa_key, "kid": "other", "alg": "RS512"},
    }


KINDS = [
    "a shared-secret key",
    "another key type",
    "another curve",
    "a key for encryption",
    "another algorithm",
]


@pytest.mark.parametrize("kind", KINDS)
def test_a_published_key_of_a_kind_sds_doesnt_use_is_skipped(
    checker, login_service, keys_sender, kind
):
    other = skipped(login_service)[kind]
    keys_sender.reply = keys_reply({"keys": [other, *login_service.published()["keys"]]})
    assert checker.check(login_service.token()).answer is Checked.WHO_IT_IS
    answer = checker.check(login_service.token(kid="other"))
    assert answer.refusal is Refusal.NOT_SIGNED_BY_THE_SERVICE


@pytest.mark.parametrize("kind", KINDS)
def test_a_set_with_no_key_sds_can_use_is_couldnt_check(checker, login_service, keys_sender, kind):
    keys_sender.reply = keys_reply({"keys": [skipped(login_service)[kind]]})
    assert checker.check(login_service.token()).answer is Checked.COULDNT_CHECK


@pytest.mark.parametrize(
    "malformed",
    [{"crv": "P-256"}, {"alg": "ES256"}, {"alg": 7}, {"use": 7}, {"kty": 7}, {"kid": 7}],
    ids=str,
)
def test_a_malformed_key_beside_good_ones_is_still_couldnt_check(
    checker, login_service, keys_sender, malformed
):
    published = login_service.published()
    bad = RSAAlgorithm.to_jwk(login_service.stranger_key.public_key(), as_dict=True)
    published["keys"].append({**bad, "kid": "bad", **malformed})
    keys_sender.reply = keys_reply(published)
    answer = checker.check(login_service.token(kid=RSA_KEY_ID))
    assert answer.answer is Checked.COULDNT_CHECK
