"""A rotation's temporary secret at Bitwarden: made, read, written, and deleted, in SDS's own
project for the client only."""

import dataclasses
import uuid

import pytest
from bitwarden_sdk import (
    ResponseForSecretIdentifiersResponse,
    ResponseForSecretResponse,
    ResponseForSecretsDeleteResponse,
    SecretDeleteResponse,
    SecretIdentifiersResponse,
    SecretsDeleteResponse,
)

from sds.identity_and_secrets.store import (
    Create,
    CreateAnswer,
    Delete,
    DeleteAnswer,
    Read,
    TemporaryRead,
    Write,
    WriteAnswer,
    create_temporary,
    delete_temporary,
    read,
    read_temporary,
    write_temporary,
)
from sds.identity_and_secrets.values import SecretValue
from sds.modules.bitwarden.temporary import temporary_key
from tests.fakes.bitwarden.conftest import not_found
from tests.modules.bitwarden.conftest import WORK

NAME = "database_password"
NO_SECRET = "Bitwarden holds no secret with its ID that the token can read"
NOT_THE_TEMPORARY_SECRET = "Bitwarden's secret isn't the temporary secret for that work and name"
A_MAIN_SECRET = "that ID is a main secret's, not a temporary secret's"
NOT_THE_SHAPE = "Bitwarden's reply wasn't the SDK's documented shape"


@pytest.fixture
def new_value():
    return SecretValue(f"made-up-new-value-{uuid.uuid4().hex}")


def _temporary_secrets(made):
    """The secrets the fake holds with the temporary key for `WORK` and `NAME`."""
    key = temporary_key(WORK, NAME)
    return [data for data in made.sdk.held() if data.key == key]


def _sent(made):
    return [call[0] for call in made.sdk.calls]


# The temporary key.


def test_the_temporary_key_is_fixed_by_the_work_and_the_name():
    assert temporary_key(WORK, NAME) == temporary_key(WORK, NAME)
    assert temporary_key(WORK, NAME) != temporary_key(WORK, "api_key")
    assert temporary_key(WORK, NAME) != temporary_key(f"{WORK} again", NAME)


def test_the_temporary_key_holds_nothing_the_works_name_holds():
    work = "a made-up work named with spaces, a comma, and SOME CAPITALS "
    key = temporary_key(work, NAME)
    assert key == key.strip()
    assert "made-up" not in key
    assert "CAPITALS" not in key
    assert len(key) == len(temporary_key("w", NAME))


# Make's step: create.


def test_a_create_lists_then_makes_the_temporary_secret_in_sdss_own_project(made, new_value):
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    (held,) = _temporary_secrets(made)
    assert answer == CreateAnswer(NAME, Create.CREATED, secret_id=str(held.id))
    assert made.sdk.calls == [
        ("login", (made.token.reveal(),), {}),
        ("list_secrets", (made.organization_id,), {}),
        (
            "create",
            (
                made.organization_id,
                temporary_key(WORK, NAME),
                new_value.reveal(),
                "",
                [uuid.UUID(made.project_id)],
            ),
            {},
        ),
        ("list_secrets", (made.organization_id,), {}),
    ]
    assert held.project_id == uuid.UUID(made.project_id)
    assert held.value == new_value.reveal()


def test_a_create_whose_list_after_shows_a_second_secret_couldnt_check(made, new_value):
    """Another create for the same work and name lands between this create's list and its create,
    so the list after it shows two: couldn't check, never created."""
    made.sdk.list_reply = [made.sdk.list_secrets(made.organization_id)]
    made.holds_temporary()
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert len(_temporary_secrets(made)) == 2
    assert answer == CreateAnswer(
        NAME,
        Create.COULDNT_CHECK,
        reason="Bitwarden holds more than one temporary secret for that work and name",
    )


def test_a_create_inside_anothers_create_writes_into_its_secret_and_both_answer_created(
    made, new_value, monkeypatch
):
    """A second create for the same work and name runs whole between the first's create and its
    list after: it finds the first's secret and writes its own value into it. Both answer created
    with one ID, and the secret holds the second's value. This is what happens today, not a rule:
    one create for each work and name at a time is the caller's to ensure."""
    second_value = SecretValue(f"made-up-second-value-{uuid.uuid4().hex}")
    create = made.sdk.create
    second = []

    def create_then_the_second(*args, **kwargs):
        reply = create(*args, **kwargs)
        second.append(create_temporary(made.temporary(), made.client, WORK, NAME, second_value))
        return reply

    monkeypatch.setattr(made.sdk, "create", create_then_the_second)
    first = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    (held,) = _temporary_secrets(made)
    assert first == CreateAnswer(NAME, Create.CREATED, secret_id=str(held.id))
    assert second == [first]
    assert held.value == second_value.reveal()
    assert _sent(made) == [
        "login",
        "list_secrets",
        "create",
        "login",
        "list_secrets",
        "get",
        "update",
        "list_secrets",
    ]


def test_a_create_the_list_after_doesnt_show_couldnt_check(made, new_value):
    empty = made.sdk.list_secrets(made.organization_id)
    made.sdk.list_reply = [empty, empty]
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer == CreateAnswer(
        NAME,
        Create.COULDNT_CHECK,
        reason="Bitwarden's list after the create didn't show the new secret",
    )


def test_a_create_repeated_after_its_reply_was_lost_makes_no_second_secret(made, new_value):
    temporary = made.temporary()
    made.sdk.create_reply = TimeoutError("made-up lost reply")
    first = create_temporary(temporary, made.client, WORK, NAME, new_value)
    assert first == CreateAnswer(
        NAME, Create.COULDNT_CHECK, reason="Bitwarden's create raised TimeoutError"
    )
    made.sdk.create_reply = None
    again = create_temporary(temporary, made.client, WORK, NAME, new_value)
    (held,) = _temporary_secrets(made)
    assert again == CreateAnswer(NAME, Create.CREATED, secret_id=str(held.id))
    assert _sent(made)[-3:] == ["list_secrets", "get", "update"]
    assert held.value == new_value.reveal()


def test_a_create_that_finds_its_temporary_secret_writes_the_value_into_it(made, new_value):
    secret_id = made.holds_temporary(value="made-up-earlier-value")
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer == CreateAnswer(NAME, Create.CREATED, secret_id=secret_id)
    assert _sent(made) == ["login", "list_secrets", "get", "update"]
    assert made.sdk.calls[-1][1][1] == secret_id
    assert len(_temporary_secrets(made)) == 1


def test_a_create_ignores_the_same_key_in_another_project(made, new_value):
    elsewhere = made.holds_temporary(project_id=made.other_project_id)
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer.answer is Create.CREATED
    assert answer.secret_id != elsewhere
    assert _sent(made) == ["login", "list_secrets", "create", "list_secrets"]


def test_a_create_that_finds_two_temporary_secrets_couldnt_check_and_sends_nothing(made, new_value):
    made.holds_temporary()
    made.holds_temporary()
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer == CreateAnswer(
        NAME,
        Create.COULDNT_CHECK,
        reason="Bitwarden holds more than one temporary secret for that work and name",
    )
    assert _sent(made) == ["login", "list_secrets"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"project_id": "other"}, "Bitwarden's secret is in another project"),
        ({"key": "made_up_other_key"}, NOT_THE_TEMPORARY_SECRET),
        ({"id": uuid.uuid4()}, "Bitwarden answered for another secret"),
    ],
)
def test_a_listed_temporary_secret_its_read_doesnt_confirm_couldnt_check(
    made, new_value, change, reason
):
    secret_id = made.holds_temporary()
    temporary = made.temporary()
    listed = made.sdk.list_secrets(made.organization_id)
    made.sdk.calls.clear()
    made.sdk.list_reply = listed
    reply = made.sdk.replies[secret_id]
    if change.get("project_id") == "other":
        change = {"project_id": uuid.UUID(made.other_project_id)}
    made.sdk.replies[secret_id] = ResponseForSecretResponse(
        True, dataclasses.replace(reply.data, **change)
    )
    answer = create_temporary(temporary, made.client, WORK, NAME, new_value)
    assert answer == CreateAnswer(NAME, Create.COULDNT_CHECK, reason=reason)
    assert _sent(made) == ["login", "list_secrets", "get"]


def test_a_listed_temporary_secret_gone_by_its_read_couldnt_check(made, new_value):
    secret_id = made.holds_temporary()
    made.sdk.list_reply = made.sdk.list_secrets(made.organization_id)
    del made.sdk.replies[secret_id]
    made.sdk.calls.clear()
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer == CreateAnswer(NAME, Create.COULDNT_CHECK, reason=NO_SECRET)
    assert _sent(made) == ["login", "list_secrets", "get"]


@pytest.mark.parametrize(
    "reply",
    [
        Exception("made-up failure"),
        not_found(),
        object(),
        ResponseForSecretResponse(True, None),
        ResponseForSecretIdentifiersResponse(False, None),
        ResponseForSecretIdentifiersResponse(True, None),
    ],
)
def test_a_list_that_fails_couldnt_check_and_nothing_is_made(made, new_value, reply):
    made.sdk.list_reply = reply
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer.answer is Create.COULDNT_CHECK
    assert "create" not in _sent(made)
    assert made.sdk.held() == []


@pytest.mark.parametrize(
    "change",
    [
        {"organization_id": uuid.uuid4()},
        {"id": "not-a-uuid"},
        {"key": None},
        {"project_ids": None},
        {"project_ids": ["not-a-uuid"]},
    ],
)
def test_a_listed_identifier_of_another_shape_couldnt_check_and_nothing_is_made(
    made, new_value, change
):
    made.holds("api_key")
    listed = made.sdk.list_secrets(made.organization_id)
    made.sdk.calls.clear()
    (identifier,) = listed.data.data
    changed = dataclasses.replace(identifier, **change)
    made.sdk.list_reply = ResponseForSecretIdentifiersResponse(
        True, SecretIdentifiersResponse([changed])
    )
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer.answer is Create.COULDNT_CHECK
    assert _sent(made) == ["login", "list_secrets"]


# Once the create is sent, it may have landed: whatever fails after that is never refused.
@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (Exception("made-up failure"), "Bitwarden's create raised Exception"),
        (not_found(), "Bitwarden answered the create with not found"),
        (object(), NOT_THE_SHAPE),
        (ResponseForSecretResponse(False, None), NOT_THE_SHAPE),
    ],
)
def test_a_create_that_fails_once_sent_couldnt_check_and_is_never_refused(
    made, new_value, reply, reason
):
    made.sdk.create_reply = reply
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer == CreateAnswer(NAME, Create.COULDNT_CHECK, reason=reason)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"project_id": "other"}, "Bitwarden's secret is in another project"),
        ({"project_id": None}, "Bitwarden's secret is in no project"),
        ({"organization_id": uuid.uuid4()}, "Bitwarden's secret is in another organization"),
        ({"key": "made_up_other_key"}, "Bitwarden's reply to the create isn't what was sent"),
        ({"note": "a made-up note"}, "Bitwarden's reply to the create isn't what was sent"),
        ({"value": "made-up-other-value"}, "Bitwarden's reply to the create isn't what was sent"),
        ({"id": "main"}, "Bitwarden's reply to the create named a main secret"),
    ],
)
def test_a_create_reply_that_isnt_the_secret_sent_couldnt_check(made, new_value, change, reason):
    key = temporary_key(WORK, NAME)
    reply = made.secret(
        made.an_id(), made.organization_id, made.project_id, new_value.reveal(), key
    )
    if change.get("project_id") == "other":
        change = {"project_id": uuid.UUID(made.other_project_id)}
    if change.get("id") == "main":
        change = {"id": uuid.UUID(made.ids[NAME])}
    made.sdk.create_reply = ResponseForSecretResponse(
        True, dataclasses.replace(reply.data, **change)
    )
    answer = create_temporary(made.temporary(), made.client, WORK, NAME, new_value)
    assert answer == CreateAnswer(NAME, Create.COULDNT_CHECK, reason=reason)


@pytest.mark.parametrize("name", ["api_key", "unmapped_name"])
def test_a_create_for_a_name_outside_the_writable_set_is_refused_and_asks_nothing(
    made, new_value, name
):
    answer = create_temporary(made.temporary(), made.client, WORK, name, new_value)
    assert answer == CreateAnswer(
        name, Create.REFUSED, reason="this store doesn't write that secret"
    )
    assert made.built_for == []


# Release's step: read and write by ID.


def test_a_read_by_id_gives_the_temporary_secrets_value(made):
    secret_id = made.holds_temporary(value="made-up-temporary-value")
    answer = read_temporary(made.temporary(), made.client, WORK, NAME, secret_id)
    assert answer.answer is TemporaryRead.THE_VALUE
    assert answer.value == SecretValue("made-up-temporary-value")
    assert made.sdk.calls[1:] == [("get", (secret_id,), {})]


def test_a_write_by_id_writes_into_the_temporary_secret_with_its_key_unchanged(made, new_value):
    secret_id = made.holds_temporary()
    answer = write_temporary(made.temporary(), made.client, WORK, NAME, secret_id, new_value)
    assert answer == WriteAnswer(NAME, Write.WRITTEN)
    assert made.sdk.calls[1:] == [
        ("get", (secret_id,), {}),
        (
            "update",
            (
                made.organization_id,
                secret_id,
                temporary_key(WORK, NAME),
                new_value.reveal(),
                "",
                [uuid.UUID(made.project_id)],
            ),
            {},
        ),
    ]


def test_the_swap_reads_the_main_secret_by_name_and_the_temporary_secret_by_id(made):
    """The main secret is read by a store built on SDS's own project, by name; the temporary
    secret by ID. In the client's other project, neither gives a value."""
    made.holds(NAME, "made-up-main-value")
    secret_id = made.holds_temporary(value="made-up-temporary-value")
    main = read(made.store(), made.client, NAME)
    temporary = read_temporary(made.temporary(), made.client, WORK, NAME, secret_id)
    assert main.value == SecretValue("made-up-main-value")
    assert temporary.value == SecretValue("made-up-temporary-value")

    made.sdk.replies[made.ids[NAME]] = made.secret(
        made.ids[NAME], made.organization_id, made.other_project_id, "made-up-main-value"
    )
    elsewhere = made.holds_temporary(project_id=made.other_project_id)
    main = read(made.store(), made.client, NAME)
    temporary = read_temporary(made.temporary(), made.client, WORK, NAME, elsewhere)
    assert main.answer is Read.COULDNT_CHECK
    assert main.value is None
    assert temporary.answer is TemporaryRead.REFUSED
    assert temporary.value is None


def _by_id(made, operation, secret_id, value):
    temporary = made.temporary()
    if operation == "read":
        return read_temporary(temporary, made.client, WORK, NAME, secret_id)
    if operation == "write":
        return write_temporary(temporary, made.client, WORK, NAME, secret_id, value)
    return delete_temporary(temporary, made.client, WORK, NAME, secret_id)


REFUSED = {
    "read": TemporaryRead.REFUSED,
    "write": Write.REFUSED,
    "delete": Delete.REFUSED,
}
BY_ID = ["read", "write", "delete"]


@pytest.mark.parametrize("operation", BY_ID)
@pytest.mark.parametrize(
    ("place", "reason"),
    [
        ("other", "Bitwarden's secret is in another project"),
        (None, "Bitwarden's secret is in no project"),
        ("organization", "Bitwarden's secret is in another organization"),
    ],
)
def test_by_id_a_secret_outside_sdss_own_project_is_refused_after_the_read_only(
    made, new_value, operation, place, reason
):
    secret_id = made.holds_temporary(project_id=made.other_project_id)
    reply = made.sdk.replies[secret_id]
    change = {
        "other": {},
        None: {"project_id": None},
        "organization": {"organization_id": uuid.uuid4(), "project_id": uuid.UUID(made.project_id)},
    }[place]
    made.sdk.replies[secret_id] = ResponseForSecretResponse(
        True, dataclasses.replace(reply.data, **change)
    )
    answer = _by_id(made, operation, secret_id, new_value)
    assert answer.answer is REFUSED[operation]
    assert answer.reason == reason
    assert _sent(made) == ["login", "get"]


@pytest.mark.parametrize("operation", BY_ID)
@pytest.mark.parametrize(
    "key",
    [
        "made_up_key",
        "database_password",
        temporary_key("another made-up work", NAME),
        temporary_key(WORK, "api_key"),
    ],
)
def test_by_id_a_secret_whose_key_isnt_the_temporary_key_is_refused_after_the_read_only(
    made, new_value, operation, key
):
    secret_id = made.holds_temporary(key=key)
    answer = _by_id(made, operation, secret_id, new_value)
    assert answer.answer is REFUSED[operation]
    assert answer.reason == NOT_THE_TEMPORARY_SECRET
    assert _sent(made) == ["login", "get"]


@pytest.mark.parametrize("operation", BY_ID)
@pytest.mark.parametrize("main", ["database_password", "api_key"])
def test_by_id_a_main_secrets_id_is_refused_and_bitwarden_isnt_asked(
    made, new_value, operation, main
):
    made.holds(main, key=temporary_key(WORK, NAME))
    answer = _by_id(made, operation, made.ids[main], new_value)
    assert answer.answer is REFUSED[operation]
    assert answer.reason == A_MAIN_SECRET
    assert made.sdk.calls == []
    assert made.sdk.replies[made.ids[main]] is not None


@pytest.mark.parametrize("operation", BY_ID)
@pytest.mark.parametrize(
    "secret_id",
    [
        "not-a-uuid",
        "6F9619FF-8B86-D011-B42D-00C04FC964FF",
        "{6f9619ff-8b86-d011-b42d-00c04fc964ff}",
    ],
)
def test_by_id_an_id_of_another_shape_is_refused_without_repeating_it(
    made, new_value, operation, secret_id
):
    answer = _by_id(made, operation, secret_id, new_value)
    assert answer.answer is REFUSED[operation]
    assert answer.reason == "the temporary secret's ID isn't a UUID in lowercase hex"
    assert made.sdk.calls == []


@pytest.mark.parametrize("operation", BY_ID)
def test_by_id_a_name_outside_the_writable_set_is_refused_and_asks_nothing(
    made, new_value, operation
):
    secret_id = made.holds_temporary(name="api_key")
    temporary = made.temporary()
    if operation == "read":
        answer = read_temporary(temporary, made.client, WORK, "api_key", secret_id)
    elif operation == "write":
        answer = write_temporary(temporary, made.client, WORK, "api_key", secret_id, new_value)
    else:
        answer = delete_temporary(temporary, made.client, WORK, "api_key", secret_id)
    assert answer.answer is REFUSED[operation]
    assert answer.reason == "this store doesn't write that secret"
    assert made.built_for == []


@pytest.mark.parametrize("operation", ["read", "write"])
def test_by_id_an_id_the_token_cant_read_is_refused(made, new_value, operation):
    answer = _by_id(made, operation, made.an_id(), new_value)
    assert answer.answer is REFUSED[operation]
    assert answer.reason == NO_SECRET


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (Exception("made-up failure"), "Bitwarden's write raised Exception"),
        (
            not_found(),
            "Bitwarden answered the write with not found: "
            "the secret is gone or the token may not write it",
        ),
    ],
)
def test_a_write_by_id_that_fails_once_sent_couldnt_check_and_is_never_refused(
    made, new_value, error, reason
):
    secret_id = made.holds_temporary()
    made.sdk.update_replies[secret_id] = error
    answer = write_temporary(made.temporary(), made.client, WORK, NAME, secret_id, new_value)
    assert answer == WriteAnswer(NAME, Write.COULDNT_CHECK, reason=reason)


def test_a_write_by_id_checks_the_reply_as_a_write_by_name_does(made, new_value):
    secret_id = made.holds_temporary()
    reply = made.secret(
        secret_id,
        made.organization_id,
        made.project_id,
        "made-up-other-value",
        temporary_key(WORK, NAME),
    )
    made.sdk.update_replies[secret_id] = reply
    answer = write_temporary(made.temporary(), made.client, WORK, NAME, secret_id, new_value)
    assert answer == WriteAnswer(
        NAME, Write.COULDNT_CHECK, reason="Bitwarden's reply to the write didn't show the value"
    )


# Watch and report's step: delete.


def test_a_delete_reads_the_temporary_secret_then_deletes_that_one_secret(made):
    secret_id = made.holds_temporary()
    answer = delete_temporary(made.temporary(), made.client, WORK, NAME, secret_id)
    assert answer == DeleteAnswer(NAME, Delete.DELETED)
    assert made.sdk.calls[1:] == [("get", (secret_id,), {}), ("delete", ([secret_id],), {})]
    assert _temporary_secrets(made) == []


def test_a_delete_of_an_id_the_token_cant_read_is_not_there_never_deleted(made):
    answer = delete_temporary(made.temporary(), made.client, WORK, NAME, made.an_id())
    assert answer == DeleteAnswer(NAME, Delete.NOT_THERE)
    assert _sent(made) == ["login", "get"]


def test_a_delete_repeated_after_it_landed_does_no_harm(made):
    secret_id = made.holds_temporary()
    made.holds(NAME)
    temporary = made.temporary()
    assert delete_temporary(temporary, made.client, WORK, NAME, secret_id).answer is Delete.DELETED
    again = delete_temporary(temporary, made.client, WORK, NAME, secret_id)
    assert again.answer is Delete.NOT_THERE
    assert _sent(made) == ["login", "get", "delete", "get"]
    assert made.ids[NAME] in made.sdk.replies


def _delete_reply(kind, secret_id):
    """A delete reply of `kind` for `secret_id`, or `kind` itself when it isn't a kind's name."""
    deleted = SecretDeleteResponse(uuid.UUID(secret_id))
    another = SecretDeleteResponse(uuid.uuid4())
    entries = {
        "with an error": [dataclasses.replace(deleted, error="made-up error")],
        "for another secret": [another],
        "for two secrets": [deleted, another],
        "for no secret": [],
    }
    if not isinstance(kind, str):
        return kind
    return ResponseForSecretsDeleteResponse(True, SecretsDeleteResponse(entries[kind]))


NOT_DELETED = "Bitwarden's reply to the delete didn't show that one secret deleted"


# Once the delete is sent, it may have landed: whatever fails after that is never deleted or
# refused.
@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        ("with an error", NOT_DELETED),
        ("for another secret", NOT_DELETED),
        ("for two secrets", NOT_DELETED),
        ("for no secret", NOT_DELETED),
        (ResponseForSecretsDeleteResponse(False, None), NOT_THE_SHAPE),
        (ResponseForSecretsDeleteResponse(True, None), NOT_THE_SHAPE),
        (object(), NOT_THE_SHAPE),
        (Exception("made-up failure"), "Bitwarden's delete raised Exception"),
        (not_found(), "Bitwarden answered the delete with not found"),
    ],
)
def test_a_delete_that_fails_once_sent_couldnt_check(made, reply, reason):
    secret_id = made.holds_temporary()
    made.sdk.delete_reply = _delete_reply(reply, secret_id)
    answer = delete_temporary(made.temporary(), made.client, WORK, NAME, secret_id)
    assert answer == DeleteAnswer(NAME, Delete.COULDNT_CHECK, reason=reason)


@pytest.mark.parametrize("operation", ["create", *BY_ID])
def test_a_reason_never_holds_the_value_or_the_token(made, new_value, operation):
    leaked = Exception(f"the server echoed {new_value.reveal()} and {made.token.reveal()}")
    secret_id = made.holds_temporary()
    temporary = made.temporary()
    if operation == "create":
        made.sdk.create_reply = leaked
        del made.sdk.replies[secret_id]
        answer = create_temporary(temporary, made.client, WORK, NAME, new_value)
    else:
        made.sdk.replies[secret_id] = leaked
        answer = _by_id(made, operation, secret_id, new_value)
    assert answer.reason
    assert new_value.reveal() not in answer.reason
    assert made.token.reveal() not in answer.reason
    assert "echoed" not in answer.reason


def test_the_temporary_secrets_part_never_reads_by_name_or_writes_by_name(made):
    temporary = made.temporary()
    assert not hasattr(temporary, "look_up")
    assert not hasattr(temporary, "write_value")
    assert not hasattr(made.store(), "create_temporary")
    assert not hasattr(made.writer(), "delete_temporary")
    assert made.token.reveal() not in repr(temporary)


# A copy's temporary secret: named by a copy of a writable secret, with no ID in the map.

COPY = "database_password_kept"


def test_a_copy_of_a_writable_secret_is_made_read_written_and_deleted(made, new_value):
    temporary = made.temporary(copies={COPY: NAME})

    created = create_temporary(temporary, made.client, WORK, COPY, new_value)
    assert created.answer is Create.CREATED
    assert created.secret_id is not None
    read_back = read_temporary(temporary, made.client, WORK, COPY, created.secret_id)
    assert read_back.value == new_value
    other = SecretValue("made-up-other-value")
    written = write_temporary(temporary, made.client, WORK, COPY, created.secret_id, other)
    assert written.answer is Write.WRITTEN
    deleted = delete_temporary(temporary, made.client, WORK, COPY, created.secret_id)
    assert deleted.answer is Delete.DELETED


def test_a_copy_isnt_a_name_the_writer_may_write(made, new_value):
    made.temporary(copies={COPY: NAME})
    with pytest.raises(ValueError, match="isn't in the map"):
        made.writer(writable={NAME, COPY})


@pytest.mark.parametrize(
    ("copies", "named"),
    [
        ({COPY: "api_key"}, "copies a secret it may not write"),
        ({NAME: NAME}, "has an ID in the map"),
        ({"Database-Copy": NAME}, "isn't a secret's name"),
        ([COPY], "map of names"),
    ],
)
def test_a_bad_copy_is_refused_by_naming_the_part(made, copies, named):
    with pytest.raises(ValueError, match=named):
        made.temporary(copies=copies)
