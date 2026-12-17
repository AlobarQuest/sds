"""The Bitwarden token is read from where it's placed at each login (D-168), never held.

A login reads the placed source once, and a kept session reads nothing. After a call with the
session fails, the next login reads the source anew, so a token rotated in place is the one it
sends. A source that's not there, couldn't check, raises, gives what isn't an answer, or gives a
value not of the BWS access token's shape fails the login as `Unusable`, which reaches the caller
as couldn't check, with a reason that says which and never holds the value.
"""

import pytest

from sds.identity_and_secrets.placed_file import CredentialAnswer, PlacedFile
from sds.identity_and_secrets.store import Read, read
from sds.identity_and_secrets.values import SecretValue
from sds.modules.bitwarden.account import Account
from sds.modules.bitwarden.replies import Unusable
from tests.fakes.bitwarden.conftest import a_token
from tests.modules.bitwarden.conftest import IDENTITY

API = "https://api.made-up.example"


def logins(made) -> list[object]:
    return [call[1] for call in made.sdk.calls if call[0] == "login"]


def test_a_good_token_logs_in(made):
    made.holds("database_password")
    answer = read(made.store(), made.client, "database_password")
    assert answer.answer is Read.THE_VALUE
    assert logins(made) == [(made.token.reveal(),)]


def test_a_token_in_a_placed_file_logs_in(made, tmp_path):
    path = tmp_path / "bitwarden-token"
    path.write_text(made.token.reveal())
    path.chmod(0o400)
    made.holds("database_password")
    answer = read(made.store(token=PlacedFile(path)), made.client, "database_password")
    assert answer.answer is Read.THE_VALUE
    assert logins(made) == [(made.token.reveal(),)]


def test_the_token_is_read_at_login_not_when_the_store_is_built(made):
    made.holds("database_password")
    store = made.store()
    assert made.source.reads == 0
    read(store, made.client, "database_password")
    assert made.source.reads == 1
    read(store, made.client, "database_password")
    assert made.source.reads == 1


def test_a_token_rotated_in_place_is_sent_at_the_next_login(made):
    made.holds("database_password")
    store = made.store()
    read(store, made.client, "database_password")
    rotated = a_token()
    made.source.holds(rotated)
    made.sdk.replies[made.ids["api_key"]] = Exception("made-up server failure")
    assert read(store, made.client, "api_key").answer is Read.COULDNT_CHECK
    assert read(store, made.client, "database_password").answer is Read.THE_VALUE
    assert logins(made) == [(made.token.reveal(),), (rotated.reveal(),)]
    assert made.source.reads == 2


@pytest.mark.parametrize(
    ("answer", "raises", "named"),
    [
        (CredentialAnswer(Read.NOT_THERE), None, " isn't there"),
        (
            CredentialAnswer(Read.COULDNT_CHECK, reason="the file is empty"),
            None,
            " couldn't be read",
        ),
        (None, OSError("made-up failure"), " couldn't be read: OSError"),
        ("made-up text, not an answer", None, "'s source gave what isn't an answer"),
        (
            CredentialAnswer(Read.THE_VALUE, SecretValue("made-up-token-not-of-the-shape")),
            None,
            " isn't of its shape",
        ),
    ],
)
def test_a_failed_read_of_the_token_fails_the_login_with_no_value(made, answer, raises, named):
    made.holds("database_password")
    made.source.answer = answer
    made.source.raises = raises
    store = made.store()
    given = read(store, made.client, "database_password")
    assert given.answer is Read.COULDNT_CHECK
    assert given.reason == "the Bitwarden access token" + named
    assert "made-up" not in given.reason
    assert made.token.reveal() not in given.reason
    assert logins(made) == []
    assert made.built_for == []


def test_a_failed_read_raises_unusable_from_the_account(made):
    made.source.answer = CredentialAnswer(Read.NOT_THERE)
    account = Account(
        made.client, made.organization_id, made.project_id, made.ids, made.source, API, IDENTITY
    )
    with pytest.raises(Unusable, match="the Bitwarden access token isn't there"):
        account.get(made.ids["database_password"])


def test_a_reason_redacts_text_of_a_secrets_shape(made):
    account = Account(
        made.client, made.organization_id, made.project_id, made.ids, made.source, API, IDENTITY
    )
    other = a_token()
    reason = account.reason(Unusable(f"made-up text holding {other.reveal()}"))
    assert reason == "made-up text holding <BWS access token>"
