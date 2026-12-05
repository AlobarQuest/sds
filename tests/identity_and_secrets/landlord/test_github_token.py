"""The landlord caller's ask for a GitHub token: a token, refused, or couldn't check."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from sds.identity_and_secrets.landlord import (
    GITHUB_TOKEN_PATH,
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    TOKEN_STATUS,
    CredentialAnswer,
    GitHubToken,
    GitHubTokenAnswer,
    LandlordCaller,
    Refusal,
)
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import (
    CREDENTIAL,
    EXPECTED,
    GITHUB_LIFETIME,
    GITHUB_TOKEN,
    HOST,
    NOW,
    RESOURCE_NAME,
    TIMEOUT,
    reply,
    token_body,
)


def test_a_token_holds_the_token_as_a_secret_the_repository_and_the_expiry(ask):
    answer = ask()
    assert answer.answer is GitHubToken.A_TOKEN
    assert isinstance(answer.token, SecretValue)
    assert answer.token.reveal() == f"{GITHUB_TOKEN}-1"
    assert answer.repository == EXPECTED
    assert answer.expires_at == NOW + GITHUB_LIFETIME
    assert answer.refusal is None
    assert answer.reason == ""


def test_the_ask_is_one_post_to_the_path_with_the_name_alone_and_the_credential_in_its_header(
    ask, landlord
):
    ask()
    [sent] = landlord.sent
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, GITHUB_TOKEN_PATH)
    assert sent.json == {RESOURCE: RESOURCE_NAME}
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
    assert EXPECTED.encode() not in (sent.body or b"")


def test_a_name_not_on_the_clients_list_is_refused(ask, landlord):
    answer = ask("client-b-app")
    assert answer.answer is GitHubToken.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert answer.token is None
    assert len(landlord.sent) == 1


@pytest.mark.parametrize(
    "name",
    [
        "",
        "Client-A-App",
        "-client-a",
        "client-a-",
        "client_a",
        "client.a",
        "client a",
        "client-a/app",
        "a" * 64,
        "client-a\n",
        7,
        None,
    ],
)
def test_a_name_of_the_wrong_shape_is_refused_and_nothing_is_read_or_sent(
    ask, landlord, placed, name
):
    answer = ask(name)
    assert answer.answer is GitHubToken.REFUSED
    assert answer.refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize("name", ["a", "0", "a" * 63, "client-a-app-2"])
def test_a_name_of_the_right_shape_is_sent(ask, landlord, name):
    ask(name)
    assert len(landlord.sent) == 1


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        (CredentialAnswer(Read.NOT_THERE), "isn't there"),
        (CredentialAnswer(Read.COULDNT_CHECK, reason="the file can't be read"), "couldn't be read"),
        ("not an answer", "isn't an answer"),
    ],
)
def test_a_credential_that_isnt_the_value_couldnt_check_and_sends_nothing(
    ask, landlord, placed, answer, says
):
    placed.answer = answer
    result = ask()
    assert result.answer is GitHubToken.COULDNT_CHECK
    assert says in result.reason
    assert landlord.sent == []


def test_a_credential_source_that_raises_couldnt_check_naming_only_the_type(ask, landlord, placed):
    placed.raises = OSError("the placed file at /a/made-up/path")
    result = ask()
    assert result.answer is GitHubToken.COULDNT_CHECK
    assert "OSError" in result.reason
    assert "made-up/path" not in result.reason
    assert landlord.sent == []


def test_no_answer_couldnt_check(ask, landlord):
    landlord.raises = TimeoutError("timed out")
    result = ask()
    assert result.answer is GitHubToken.COULDNT_CHECK
    assert "no answer" in result.reason
    assert len(landlord.sent) == 1


def test_the_guard_refusing_a_body_that_holds_the_credential_couldnt_check(ask, landlord):
    result = ask(CREDENTIAL)
    assert result.answer is GitHubToken.COULDNT_CHECK
    assert "the guard refused" in result.reason
    assert landlord.sent == []


def test_the_guard_refusing_a_credential_no_header_can_hold_couldnt_check(ask, landlord, placed):
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(f"{CREDENTIAL}\x7f"))
    result = ask()
    assert result.answer is GitHubToken.COULDNT_CHECK
    assert "the guard refused" in result.reason
    assert landlord.sent == []


@pytest.mark.parametrize("status", [201, 204, 400, 401, 404, 409, 429, 500, 502, 503])
def test_a_status_the_contract_doesnt_name_couldnt_check(ask, landlord, status):
    landlord.answer(reply(status, token_body()))
    result = ask()
    assert result.answer is GitHubToken.COULDNT_CHECK
    assert str(status) in result.reason


def test_a_redirect_couldnt_check(ask, landlord):
    landlord.answer(reply(302, {}))
    assert ask().answer is GitHubToken.COULDNT_CHECK


def test_the_contracts_two_statuses_are_the_ones_answered(ask, landlord):
    landlord.answer(reply(TOKEN_STATUS, token_body()))
    assert ask().answer is GitHubToken.A_TOKEN
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}))
    assert ask().answer is GitHubToken.REFUSED


@pytest.mark.parametrize("expected", ["", "  ", 7, None, b"client-a/app"])
def test_an_expected_repository_that_isnt_text_is_a_mistake_by_the_caller(ask, expected):
    with pytest.raises(ValueError, match="expected repository"):
        ask(expected=expected)


@pytest.mark.parametrize("now", [datetime(2026, 12, 5, 17, 0), "2026-12-05T17:00:00+00:00", None])
def test_a_time_without_a_zone_is_a_mistake_by_the_caller(ask, landlord, now):
    with pytest.raises(ValueError, match="time"):
        ask(now=now)
    assert landlord.sent == []


@pytest.mark.parametrize(
    ("host", "credential", "timeout"),
    [
        ("Landlord.example.test", "placed", TIMEOUT),
        ("landlord.example.test:443", "placed", TIMEOUT),
        ("landlord", "placed", TIMEOUT),
        (7, "placed", TIMEOUT),
        (HOST, "not a source", TIMEOUT),
        (HOST, SecretValue(CREDENTIAL), TIMEOUT),
        (HOST, "placed", 0),
        (HOST, "placed", True),
    ],
)
def test_the_caller_checks_what_its_built_with(
    placed, landlord_outbound, host, credential, timeout
):
    source = placed if credential == "placed" else credential
    with pytest.raises(ValueError):
        LandlordCaller(host, source, landlord_outbound, timeout=timeout)


def test_the_caller_is_built_with_the_outbound_guard(placed):
    not_the_guard: Any = object()
    with pytest.raises(ValueError, match="outbound guard"):
        LandlordCaller(HOST, placed, not_the_guard, timeout=TIMEOUT)


def test_an_answer_isnt_read_as_true_or_false(ask):
    answer = ask()
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": GitHubToken.A_TOKEN},
        {"answer": GitHubToken.A_TOKEN, "token": SecretValue(GITHUB_TOKEN), "repository": EXPECTED},
        {
            "answer": GitHubToken.A_TOKEN,
            "token": SecretValue(GITHUB_TOKEN),
            "repository": EXPECTED,
            "expires_at": datetime(2026, 12, 5, 18, 0),
        },
        {
            "answer": GitHubToken.A_TOKEN,
            "token": GITHUB_TOKEN,
            "repository": EXPECTED,
            "expires_at": NOW,
        },
        {"answer": GitHubToken.REFUSED},
        {"answer": GitHubToken.REFUSED, "refusal": "not_on_the_list"},
        {"answer": GitHubToken.REFUSED, "refusal": Refusal.NOT_A_NAME, "reason": "why"},
        {"answer": GitHubToken.COULDNT_CHECK},
        {"answer": GitHubToken.COULDNT_CHECK, "reason": "why", "refusal": Refusal.NOT_A_NAME},
        {"answer": GitHubToken.COULDNT_CHECK, "reason": "why", "repository": EXPECTED},
        {"answer": "a token"},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields):
    with pytest.raises(ValueError):
        GitHubTokenAnswer(**fields)


def test_each_answer_has_its_one_shape():
    token = GitHubTokenAnswer(
        GitHubToken.A_TOKEN,
        token=SecretValue(GITHUB_TOKEN),
        repository=EXPECTED,
        expires_at=datetime(2026, 12, 5, 18, 0, tzinfo=UTC),
    )
    refused = GitHubTokenAnswer(GitHubToken.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    couldnt = GitHubTokenAnswer(GitHubToken.COULDNT_CHECK, reason="why")
    assert (token.answer, refused.answer, couldnt.answer) == (
        GitHubToken.A_TOKEN,
        GitHubToken.REFUSED,
        GitHubToken.COULDNT_CHECK,
    )


def test_the_refusals_are_the_contracts_two():
    assert {refusal.value for refusal in Refusal} == {"not_on_the_list", "not_a_name"}


def test_the_request_body_is_json_with_the_one_key(ask, landlord):
    ask()
    [sent] = landlord.sent
    assert sent.body == json.dumps({RESOURCE: RESOURCE_NAME}).encode()
    assert sent.headers["Content-Type"] == "application/json"
