"""Rule 23, the landlord caller's part: the landlord credential and the GitHub token go only where
they're used.

The credential goes only into the Authorization header. The GitHub token is a secret's value from
the moment the reply is read. Neither shows in an answer, a reason, or a `repr`, including when the
landlord echoes them back.
"""

import pytest

from sds.identity_and_secrets.landlord import (
    REFUSED_KEY,
    REFUSED_STATUS,
    TOKEN_STATUS,
    CredentialAnswer,
    GitHubToken,
)
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import (
    CREDENTIAL,
    GITHUB_TOKEN,
    reply,
    token_body,
)
from tests.identity_and_secrets.landlord.test_rule_30 import ASKS, every_ask, not_of_the_shape

# Replies that echo the credential or the token back, each in a place a reason could quote.
ECHOES = [
    (TOKEN_STATUS, token_body(repository=f"{CREDENTIAL}/{GITHUB_TOKEN}")),
    (TOKEN_STATUS, token_body(expires_at=f"{CREDENTIAL} {GITHUB_TOKEN}")),
    (TOKEN_STATUS, token_body() | {CREDENTIAL: GITHUB_TOKEN}),
    (TOKEN_STATUS, f"{CREDENTIAL} {GITHUB_TOKEN}".encode()),
    (REFUSED_STATUS, {REFUSED_KEY: f"{CREDENTIAL} {GITHUB_TOKEN}"}),
    (401, {"error": f"unknown credential {CREDENTIAL}", "token": GITHUB_TOKEN}),
    (500, f"Traceback: Bearer {CREDENTIAL} {GITHUB_TOKEN}".encode()),
]


def _shows_neither(*texts: str) -> None:
    for text in texts:
        assert CREDENTIAL not in text
        assert GITHUB_TOKEN not in text


def test_rule_23_the_credential_goes_only_in_the_authorization_header(ask, landlord):
    ask()
    [sent] = landlord.sent
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
    others = [value for name, value in sent.headers.items() if name != "Authorization"]
    _shows_neither(sent.url, *others)
    assert CREDENTIAL.encode() not in (sent.body or b"")


def test_rule_23_the_github_token_is_a_secrets_value_that_never_shows(ask):
    answer = ask()
    assert answer.answer is GitHubToken.A_TOKEN
    _shows_neither(repr(answer), str(answer), repr(answer.token), answer.reason)


def test_rule_23_neither_value_shows_in_the_callers_repr(caller, ask):
    ask()
    _shows_neither(repr(caller), str(caller))


@pytest.mark.parametrize(("status", "body"), ECHOES)
def test_rule_23_a_reply_that_echoes_either_value_shows_neither(ask, landlord, status, body):
    landlord.answer(reply(status, body))
    answer = ask()
    assert answer.answer is GitHubToken.COULDNT_CHECK
    _shows_neither(repr(answer), str(answer), answer.reason)


def test_rule_23_a_wrong_repository_doesnt_show_the_token_it_came_with(ask, landlord):
    landlord.answer(reply(TOKEN_STATUS, token_body(repository="client-b/app")))
    answer = ask()
    assert answer.answer is GitHubToken.COULDNT_CHECK
    _shows_neither(repr(answer), answer.reason)


def test_rule_23_a_credential_source_whose_reason_holds_the_value_shows_none_of_it(
    ask, placed, landlord
):
    placed.answer = CredentialAnswer(Read.COULDNT_CHECK, reason=f"bad file: {CREDENTIAL}")
    answer = ask()
    assert answer.answer is GitHubToken.COULDNT_CHECK
    _shows_neither(repr(answer), answer.reason)
    assert landlord.sent == []


def test_rule_23_a_credential_source_that_raises_with_the_value_shows_none_of_it(ask, placed):
    placed.raises = OSError(f"could not open {CREDENTIAL}")
    answer = ask()
    _shows_neither(repr(answer), answer.reason)


@pytest.mark.parametrize("value", list(not_of_the_shape()))
@pytest.mark.parametrize("name", ASKS)
def test_rule_23_a_placed_credential_not_of_its_shape_isnt_in_the_reason(
    caller, placed, name, value
):
    held = not_of_the_shape()[value]
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(held))
    asked, _ = every_ask(caller)[name]
    answer = asked()
    for text in (repr(answer), str(answer), answer.reason):
        assert held.strip() not in text
