"""Rule 30, the landlord caller's part: the landlord's reply is checked whole before it's used.

A token reply is exactly the contract's three keys: a token of the right length, the expected
repository, and an expiry with a zone, after the time asked and no further than the longest
lifetime. A refusal is exactly the contract's one key with the landlord's one reason. Anything else
couldn't check, and no part of it is used.

The placed credential is checked too: a value not of the landlord credential's shape couldn't check
for every ask, and nothing is sent.
"""

from datetime import timedelta

import pytest

from sds.identity_and_secrets.landlord import (
    EXPIRES_AT,
    LONGEST_LIFETIME,
    LONGEST_TOKEN,
    REFUSED_KEY,
    REFUSED_STATUS,
    REPOSITORY,
    TOKEN,
    TOKEN_STATUS,
    GitHubToken,
    Refusal,
)
from sds.identity_and_secrets.landlord_deploy import Deploy
from sds.identity_and_secrets.landlord_launch import Remove, Start
from sds.identity_and_secrets.landlord_launch_read import ReadOut
from sds.identity_and_secrets.landlord_launch_run import Close, Run
from sds.identity_and_secrets.landlord_replies import CredentialAnswer
from sds.identity_and_secrets.landlord_set import SetVariable
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import (
    CREDENTIAL,
    EXPECTED,
    GITHUB_TOKEN,
    MERGED,
    NOW,
    RESOURCE_NAME,
    reply,
    token_body,
)
from tests.identity_and_secrets.landlord.launch.conftest import LAUNCH, START
from tests.identity_and_secrets.landlord.launch_run.conftest import RUN
from tests.identity_and_secrets.landlord.set.conftest import VALUE, VARIABLE


def _token_reply(body: object):
    return reply(TOKEN_STATUS, body)


def _couldnt(ask, landlord, body: object, status: int = TOKEN_STATUS):
    landlord.answer(reply(status, body))
    answer = ask()
    assert answer.answer is GitHubToken.COULDNT_CHECK
    assert answer.token is None
    assert answer.repository is None
    assert answer.expires_at is None
    return answer


@pytest.mark.parametrize(
    "body",
    [b"", b"not json", b"[]", b'"text"', b"null", b"{", b"[" * 100_000, b'{"token": NaN}'],
)
def test_rule_30_a_body_that_isnt_a_json_object_couldnt_check(ask, landlord, body):
    _couldnt(ask, landlord, body)


def test_rule_30_an_extra_key_couldnt_check(ask, landlord):
    _couldnt(ask, landlord, token_body() | {"permissions": {"contents": "write"}})


@pytest.mark.parametrize("missing", [TOKEN, REPOSITORY, EXPIRES_AT])
def test_rule_30_a_missing_key_couldnt_check(ask, landlord, missing):
    body = token_body()
    del body[missing]
    _couldnt(ask, landlord, body)


def test_rule_30_a_key_given_twice_couldnt_check(ask, landlord):
    body = token_body()
    given_twice = (
        f'{{"{TOKEN}": "{GITHUB_TOKEN}", "{TOKEN}": "{GITHUB_TOKEN}-2", '
        f'"{REPOSITORY}": "{EXPECTED}", "{EXPIRES_AT}": "{body[EXPIRES_AT]}"}}'
    )
    _couldnt(ask, landlord, given_twice.encode())


@pytest.mark.parametrize(
    "token",
    ["", " ", f" {GITHUB_TOKEN}", f"{GITHUB_TOKEN} ", "a b", "é", "a\x7f", 7, None, ["a"]],
)
def test_rule_30_a_token_that_isnt_one_couldnt_check(ask, landlord, token):
    _couldnt(ask, landlord, token_body() | {TOKEN: token})


def test_rule_30_a_token_past_the_longest_couldnt_check(ask, landlord):
    _couldnt(ask, landlord, token_body("a" * (LONGEST_TOKEN + 1)))


def test_rule_30_a_token_at_the_longest_is_taken(ask, landlord):
    landlord.answer(_token_reply(token_body("a" * LONGEST_TOKEN)))
    assert ask().answer is GitHubToken.A_TOKEN


@pytest.mark.parametrize(
    "repository", ["client-b/app", "client-a/other", "Client-A/app", "client-a/app/", 7, None]
)
def test_rule_30_a_repository_other_than_the_expected_one_couldnt_check(ask, landlord, repository):
    answer = _couldnt(ask, landlord, token_body() | {REPOSITORY: repository})
    assert "another repository" in answer.reason or "isn't text" in answer.reason


@pytest.mark.parametrize(
    "expires_at",
    [
        NOW.isoformat(),
        (NOW - timedelta(seconds=1)).isoformat(),
        (NOW - timedelta(days=1)).isoformat(),
    ],
    ids=["at now", "just before now", "a day before now"],
)
def test_rule_30_an_expiry_at_or_before_now_couldnt_check(ask, landlord, expires_at):
    _couldnt(ask, landlord, token_body(expires_at=expires_at))


@pytest.mark.parametrize(
    "past",
    [timedelta(seconds=1), timedelta(hours=1), timedelta(days=365)],
    ids=["just past", "an hour past", "a year past"],
)
def test_rule_30_an_expiry_past_the_longest_lifetime_couldnt_check(ask, landlord, past):
    _couldnt(ask, landlord, token_body(expires_at=(NOW + LONGEST_LIFETIME + past).isoformat()))


def test_rule_30_an_expiry_at_the_longest_lifetime_is_taken(ask, landlord):
    landlord.answer(_token_reply(token_body(expires_at=(NOW + LONGEST_LIFETIME).isoformat())))
    answer = ask()
    assert answer.answer is GitHubToken.A_TOKEN
    assert answer.expires_at == NOW + LONGEST_LIFETIME


def test_rule_30_an_expiry_in_another_zone_is_compared_as_the_same_moment(ask, landlord):
    in_another_zone = "2026-12-05T13:30:00-04:00"
    landlord.answer(_token_reply(token_body(expires_at=in_another_zone)))
    answer = ask()
    assert answer.answer is GitHubToken.A_TOKEN
    assert answer.expires_at == NOW + timedelta(minutes=30)


@pytest.mark.parametrize(
    "expires_at",
    [
        (NOW + timedelta(minutes=30)).replace(tzinfo=None).isoformat(),
        "2026-12-05",
        "half past five",
        "",
        1796490000,
        None,
    ],
    ids=["without a zone", "a date alone", "not a time", "empty", "a number", "null"],
)
def test_rule_30_an_expiry_that_isnt_a_time_with_a_zone_couldnt_check(ask, landlord, expires_at):
    _couldnt(ask, landlord, token_body() | {EXPIRES_AT: expires_at})


@pytest.mark.parametrize(
    "body",
    [
        {REFUSED_KEY: "not_a_client"},
        {REFUSED_KEY: Refusal.NOT_A_NAME.value},
        {REFUSED_KEY: "client-b-app is another client's"},
        {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value, "detail": "client-b has that name"},
        {REFUSED_KEY: None},
        {"error": "forbidden"},
        {},
    ],
)
def test_rule_30_a_403_other_than_the_one_refusal_couldnt_check(ask, landlord, body):
    answer = _couldnt(ask, landlord, body, REFUSED_STATUS)
    assert answer.refusal is None
    assert "client-b" not in answer.reason


def test_rule_30_a_403_that_isnt_json_couldnt_check(ask, landlord):
    _couldnt(ask, landlord, b"Forbidden", REFUSED_STATUS)


def test_rule_30_the_one_refusal_is_refused(ask, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}))
    answer = ask()
    assert answer.answer is GitHubToken.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST


def every_ask(caller):
    """Each of the caller's asks, with what it asks, and its couldn't check."""
    return {
        "GitHub token": (
            lambda: caller.github_token(RESOURCE_NAME, EXPECTED, NOW),
            GitHubToken.COULDNT_CHECK,
        ),
        "deploy": (lambda: caller.deploy(RESOURCE_NAME, MERGED), Deploy.COULDNT_CHECK),
        "set": (
            lambda: caller.set_variable(RESOURCE_NAME, VARIABLE, VALUE),
            SetVariable.COULDNT_CHECK,
        ),
        "start": (lambda: caller.start_launch(**(START | {"now": NOW})), Start.COULDNT_CHECK),
        "remove": (lambda: caller.remove_launch(LAUNCH), Remove.COULDNT_CHECK),
        "run": (lambda: caller.run_in_launch(**RUN), Run.COULDNT_CHECK),
        "close": (lambda: caller.close_network(LAUNCH), Close.COULDNT_CHECK),
        "read": (lambda: caller.read_out(LAUNCH), ReadOut.COULDNT_CHECK),
    }


ASKS = list(every_ask(None))


def not_of_the_shape():
    """Placed values that aren't the landlord credential's shape, each built when the tests run:
    one short, one long, another prefix, base64's padding and its other characters, the shape with
    a mark JSON escapes or a control character, and a launch's name. A secret's value never has a
    space around it."""
    shaped = CREDENTIAL
    body = shaped[len("sds" + "l_") :]
    return {
        "a character short": shaped[:-1],
        "a character long": f"{shaped}A",
        "another prefix": "sds" + "x_" + body,
        "no prefix": body,
        "padded": shaped[:-1] + "=",
        "a plus": shaped[:-1] + "+",
        "a slash": shaped[:-1] + "/",
        "a quote": shaped[:-1] + '"',
        "a backslash": shaped[:-1] + "\\",
        "a control character": shaped[:-1] + "\x7f",
        "made-up text": "-".join(("made", "up", "landlord", "credential", "for", "tests")),
        "a launch's name": "-".join(("landlord", "made", "up", "x9")),
    }


@pytest.mark.parametrize("value", list(not_of_the_shape()))
@pytest.mark.parametrize("name", ASKS)
def test_rule_30_a_placed_credential_not_of_its_shape_couldnt_check_and_sends_nothing(
    caller, placed, landlord, name, value
):
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(not_of_the_shape()[value]))
    asked, couldnt_check = every_ask(caller)[name]
    answer = asked()
    assert answer.answer is couldnt_check
    assert "isn't of its shape" in answer.reason
    assert landlord.sent == []
    assert placed.reads == 1


@pytest.mark.parametrize("name", ASKS)
def test_rule_30_a_placed_credential_of_its_shape_is_sent(caller, landlord, name):
    if name in {"remove", "run", "close", "read"}:
        caller.start_launch(**(START | {"now": NOW}))
    landlord.sent.clear()
    asked, couldnt_check = every_ask(caller)[name]
    assert asked().answer is not couldnt_check
    [sent] = landlord.sent
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
