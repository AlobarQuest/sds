"""The Bitwarden writer: the names it may write, and its three answers for a write."""

import dataclasses
import uuid

import pytest
from bitwarden_sdk import ResponseForSecretResponse

from sds.identity_and_secrets.store import Write, WriteAnswer, write
from sds.identity_and_secrets.values import SecretValue
from sds.modules.bitwarden.account import Account
from sds.modules.bitwarden.replies import Unusable
from sds.modules.bitwarden.store import BitwardenStore
from sds.modules.bitwarden.writer import BitwardenWriter
from tests.modules.bitwarden.conftest import not_found

NEW_VALUE = "made-up-new-value"


@pytest.fixture
def new_value():
    return SecretValue(f"{NEW_VALUE}-{uuid.uuid4().hex}")


def _update_call(made, value, key="made_up_key", note=""):
    secret_id = made.ids["database_password"]
    project = [uuid.UUID(made.project_id)]
    return ("update", (made.organization_id, secret_id, key, value.reveal(), note, project), {})


@pytest.mark.parametrize(
    ("writable", "named"),
    [
        ({"database_password", "unmapped_name"}, "unmapped_name"),
        ({"Database-Password"}, "may write isn't a secret's name"),
        ("database_password", "set of names"),
        (["database_password"], "set of names"),
        (None, "set of names"),
        (set(), "no name"),
    ],
)
def test_a_bad_writable_set_is_refused_by_naming_the_part(made, writable, named):
    with pytest.raises(ValueError, match=named):
        made.writer(writable=writable)


def test_the_parts_a_store_is_built_from_are_checked_for_a_writer_too(made):
    with pytest.raises(ValueError, match="project's ID"):
        made.writer(project_id="not-a-uuid")
    with pytest.raises(ValueError, match="access token"):
        made.writer(token="made-up-token-as-text")


def test_a_write_reads_the_secret_then_updates_it_in_sdss_own_project(made, new_value):
    made.holds("database_password")
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer == WriteAnswer("database_password", Write.WRITTEN)
    assert made.sdk.calls == [
        ("login", (made.token.reveal(),), {}),
        ("get", (made.ids["database_password"],), {}),
        _update_call(made, new_value),
    ]
    assert made.value_at("database_password") == new_value.reveal()


def test_a_write_sends_the_secrets_key_and_note_unchanged(made, new_value):
    made.holds("database_password", key="made_up_slot_key", note="a made-up note")
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer.answer is Write.WRITTEN
    assert made.sdk.calls[-1] == _update_call(made, new_value, "made_up_slot_key", "a made-up note")


# The pre-read checks the secret's identity only: a write lands whatever the secret holds.
@pytest.mark.parametrize("held", ["made-up-previous-value", "", "   ", " made-up-padded-value "])
def test_a_write_lands_whatever_the_secret_holds(made, new_value, held):
    made.holds("database_password", held)
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer.answer is Write.WRITTEN
    assert made.value_at("database_password") == new_value.reveal()


def test_a_write_can_be_repeated(made, new_value):
    made.holds("database_password")
    writer = made.writer()
    for _ in range(2):
        assert write(writer, made.client, "database_password", new_value).answer is Write.WRITTEN
    assert [call[0] for call in made.sdk.calls] == ["login", "get", "update", "get", "update"]


@pytest.mark.parametrize("name", ["api_key", "unmapped_name"])
def test_a_name_outside_the_writable_set_is_refused_and_bitwarden_isnt_asked(made, new_value, name):
    made.holds("api_key")
    answer = write(made.writer(), made.client, name, new_value)
    assert answer == WriteAnswer(name, Write.REFUSED, reason="this store doesn't write that secret")
    assert made.built_for == []
    assert made.sdk.calls == []


def test_the_writable_set_is_copied_when_the_writer_is_built(made, new_value):
    made.holds("api_key")
    writable = {"database_password"}
    writer = made.writer(writable=writable)
    writable.add("api_key")
    assert write(writer, made.client, "api_key", new_value).answer is Write.REFUSED
    assert made.sdk.calls == []


def test_a_secret_bitwarden_doesnt_hold_is_refused_and_nothing_is_sent(made, new_value):
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer == WriteAnswer(
        "database_password",
        Write.REFUSED,
        reason="Bitwarden holds no secret with its ID that the token can read",
    )
    assert [call[0] for call in made.sdk.calls] == ["login", "get"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"project_id": None}, "Bitwarden's secret is in no project"),
        ({"project_id": uuid.uuid4()}, "Bitwarden's secret is in another project"),
        ({"organization_id": uuid.uuid4()}, "Bitwarden's secret is in another organization"),
        ({"id": uuid.uuid4()}, "Bitwarden answered for another secret"),
        ({"key": " made_up_key"}, "Bitwarden's secret has space around its key or note"),
        ({"note": "a made-up note\n"}, "Bitwarden's secret has space around its key or note"),
        ({"note": None}, "Bitwarden's reply wasn't the SDK's documented shape"),
    ],
)
def test_a_secret_that_isnt_the_one_asked_for_couldnt_check_and_nothing_is_sent(
    made, new_value, change, reason
):
    made.holds("database_password")
    reply = made.sdk.replies[made.ids["database_password"]]
    data = dataclasses.replace(reply.data, **change)
    made.sdk.replies[made.ids["database_password"]] = ResponseForSecretResponse(True, data)
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer == WriteAnswer("database_password", Write.COULDNT_CHECK, reason=reason)
    assert [call[0] for call in made.sdk.calls] == ["login", "get"]


def test_a_failed_pre_read_couldnt_check_and_drops_the_session(made, new_value):
    made.sdk.replies[made.ids["database_password"]] = Exception("made-up failure")
    writer = made.writer()
    answer = write(writer, made.client, "database_password", new_value)
    assert answer == WriteAnswer(
        "database_password", Write.COULDNT_CHECK, reason="Bitwarden's read raised Exception"
    )
    made.holds("database_password")
    assert write(writer, made.client, "database_password", new_value).answer is Write.WRITTEN
    assert [call[0] for call in made.sdk.calls] == ["login", "get", "login", "get", "update"]


def test_a_failed_login_couldnt_check_and_nothing_is_read_or_sent(made, new_value):
    made.holds("database_password")
    made.sdk.login_reply = Exception("made-up failure")
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer == WriteAnswer(
        "database_password", Write.COULDNT_CHECK, reason="Bitwarden's login raised Exception"
    )
    assert [call[0] for call in made.sdk.calls] == ["login"]


# Once the update is sent, the write may have landed: whatever fails after that is never refused.
@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (Exception("made-up failure"), "Bitwarden's write raised Exception"),
        (TimeoutError("made-up failure"), "Bitwarden's write raised TimeoutError"),
        (
            not_found(),
            "Bitwarden answered the write with not found: "
            "the secret is gone or the token may not write it",
        ),
    ],
)
def test_an_update_that_raises_couldnt_check_and_is_never_refused(made, new_value, error, reason):
    made.holds("database_password")
    made.sdk.update_replies[made.ids["database_password"]] = error
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer == WriteAnswer("database_password", Write.COULDNT_CHECK, reason=reason)


def test_a_failed_update_drops_the_session_and_bitwardens_404_keeps_it(made, new_value):
    made.holds("database_password")
    writer = made.writer()
    secret_id = made.ids["database_password"]
    for error in (not_found(), Exception("made-up failure")):
        made.sdk.update_replies[secret_id] = error
        assert write(writer, made.client, "database_password", new_value).answer is (
            Write.COULDNT_CHECK
        )
    del made.sdk.update_replies[secret_id]
    assert write(writer, made.client, "database_password", new_value).answer is Write.WRITTEN
    assert [call[0] for call in made.sdk.calls] == [
        "login",
        "get",
        "update",
        "get",
        "update",
        "login",
        "get",
        "update",
    ]


def _update_reply(made, **change):
    made.holds("database_password")
    secret_id = made.ids["database_password"]
    reply = made.secret(secret_id, made.organization_id, made.project_id, NEW_VALUE)
    data = dataclasses.replace(reply.data, **change)
    made.sdk.update_replies[secret_id] = ResponseForSecretResponse(True, data)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"value": "made-up-other-value"}, "Bitwarden's reply to the write didn't show the value"),
        ({"value": ""}, "Bitwarden's reply to the write didn't show the value"),
        ({"key": "made_up_other_key"}, "Bitwarden's reply to the write changed the key or note"),
        ({"note": "a made-up note"}, "Bitwarden's reply to the write changed the key or note"),
        ({"project_id": None}, "Bitwarden's secret is in no project"),
        ({"id": uuid.uuid4()}, "Bitwarden answered for another secret"),
        ({"value": None}, "Bitwarden's reply wasn't the SDK's documented shape"),
    ],
)
def test_an_update_reply_that_doesnt_show_the_write_landed_couldnt_check(made, change, reason):
    _update_reply(made, **change)
    answer = write(made.writer(), made.client, "database_password", SecretValue(NEW_VALUE))
    assert answer == WriteAnswer("database_password", Write.COULDNT_CHECK, reason=reason)


@pytest.mark.parametrize("reply", [None, object(), ResponseForSecretResponse(False, None)])
def test_an_update_reply_of_another_shape_couldnt_check(made, new_value, reply):
    made.holds("database_password")
    made.sdk.update_replies[made.ids["database_password"]] = reply
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer == WriteAnswer(
        "database_password",
        Write.COULDNT_CHECK,
        reason="Bitwarden's reply wasn't the SDK's documented shape",
    )


@pytest.mark.parametrize("call", ["login", "get", "update"])
def test_a_reason_never_holds_the_value_or_the_token(made, new_value, call):
    made.holds("database_password")
    leaked = Exception(f"the server echoed {new_value.reveal()} and {made.token.reveal()}")
    if call == "login":
        made.sdk.login_reply = leaked
    elif call == "get":
        made.sdk.replies[made.ids["database_password"]] = leaked
    else:
        made.sdk.update_replies[made.ids["database_password"]] = leaked
    answer = write(made.writer(), made.client, "database_password", new_value)
    assert answer.answer is Write.COULDNT_CHECK
    assert new_value.reveal() not in answer.reason
    assert made.token.reveal() not in answer.reason
    assert "echoed" not in answer.reason


def test_the_writer_only_writes_and_the_store_only_reads(made):
    assert not hasattr(made.writer(), "look_up")
    assert not hasattr(made.store(), "write_value")
    assert not issubclass(BitwardenWriter, BitwardenStore)


def test_the_writer_never_shows_its_token(made):
    writer = made.writer()
    assert made.token.reveal() not in repr(writer)
    assert made.token.reveal() not in str(writer)


def test_an_accounts_reason_never_holds_the_token(made):
    account = Account(
        made.client,
        made.organization_id,
        made.project_id,
        made.ids,
        made.source,
        "https://api.made-up.example",
        "https://identity.made-up.example",
    )
    reason = account.reason(Unusable(f"made-up text holding {made.token.reveal()}"))
    assert made.token.reveal() not in reason
    assert reason.startswith("made-up text holding")
