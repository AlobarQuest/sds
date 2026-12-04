"""A rotation's temporary secret, at the store that serves one client: the contract."""

from dataclasses import dataclass, field, replace

import pytest

from sds.identity_and_secrets.store import (
    Create,
    CreateAnswer,
    Delete,
    DeleteAnswer,
    TemporaryRead,
    TemporaryReadAnswer,
    Write,
    WriteAnswer,
    create_temporary,
    delete_temporary,
    read_temporary,
    write_temporary,
)
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client

WORK = "a made-up rotation"
NAME = "database_password"
SECRET_ID = "a-made-up-id"


@dataclass
class FakeTemporarySecrets:
    """Answers each operation with `reply`, or raises it, and keeps every call it was asked for.
    With no reply, it answers done."""

    client: Client
    reply: object = None
    asked: list[tuple[object, ...]] = field(default_factory=list)

    def _answer(self, done: object) -> object:
        if isinstance(self.reply, BaseException):
            raise self.reply
        return done if self.reply is None else self.reply

    def create_temporary(self, work: str, name: str, value: SecretValue) -> object:
        self.asked.append(("create", work, name, value))
        return self._answer(CreateAnswer(name, Create.CREATED, secret_id=SECRET_ID))

    def read_temporary(self, work: str, name: str, secret_id: str) -> object:
        self.asked.append(("read", work, name, secret_id))
        value = SecretValue("made-up-temporary-value")
        return self._answer(TemporaryReadAnswer(name, TemporaryRead.THE_VALUE, value=value))

    def write_temporary(self, work: str, name: str, secret_id: str, value: SecretValue) -> object:
        self.asked.append(("write", work, name, secret_id, value))
        return self._answer(WriteAnswer(name, Write.WRITTEN))

    def delete_temporary(self, work: str, name: str, secret_id: str) -> object:
        self.asked.append(("delete", work, name, secret_id))
        return self._answer(DeleteAnswer(name, Delete.DELETED))


@pytest.fixture
def temporary(client):
    return FakeTemporarySecrets(client)


OPERATIONS = ["create", "read", "write", "delete"]
COULDNT_CHECK = {
    "create": Create.COULDNT_CHECK,
    "read": TemporaryRead.COULDNT_CHECK,
    "write": Write.COULDNT_CHECK,
    "delete": Delete.COULDNT_CHECK,
}


def _ask(operation, temporary, client, held, work=WORK, name=NAME, secret_id=SECRET_ID):
    if operation == "create":
        return create_temporary(temporary, client, work, name, held)
    if operation == "read":
        return read_temporary(temporary, client, work, name, secret_id)
    if operation == "write":
        return write_temporary(temporary, client, work, name, secret_id, held)
    return delete_temporary(temporary, client, work, name, secret_id)


def test_each_operation_hands_the_store_the_work_the_name_and_the_id(temporary, client, held):
    assert create_temporary(temporary, client, WORK, NAME, held) == CreateAnswer(
        NAME, Create.CREATED, secret_id=SECRET_ID
    )
    assert read_temporary(temporary, client, WORK, NAME, SECRET_ID).answer is (
        TemporaryRead.THE_VALUE
    )
    assert write_temporary(temporary, client, WORK, NAME, SECRET_ID, held) == WriteAnswer(
        NAME, Write.WRITTEN
    )
    assert delete_temporary(temporary, client, WORK, NAME, SECRET_ID) == DeleteAnswer(
        NAME, Delete.DELETED
    )
    assert temporary.asked == [
        ("create", WORK, NAME, held),
        ("read", WORK, NAME, SECRET_ID),
        ("write", WORK, NAME, SECRET_ID, held),
        ("delete", WORK, NAME, SECRET_ID),
    ]


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("work", ["", "   ", None, 7])
def test_an_operation_with_no_work_named_raises_and_asks_nothing(
    temporary, client, held, operation, work
):
    with pytest.raises(ValueError, match="names its work"):
        _ask(operation, temporary, client, held, work=work)
    assert temporary.asked == []


@pytest.mark.parametrize("operation", ["read", "write", "delete"])
@pytest.mark.parametrize("secret_id", ["", "   ", None, 7])
def test_an_operation_by_id_with_no_id_raises_and_asks_nothing(
    temporary, client, held, operation, secret_id
):
    with pytest.raises(ValueError, match="temporary secret's ID"):
        _ask(operation, temporary, client, held, secret_id=secret_id)
    assert temporary.asked == []


@pytest.mark.parametrize("operation", OPERATIONS)
def test_a_name_of_the_wrong_shape_or_another_clients_secret_raises_and_asks_nothing(
    temporary, client, other_client, held, operation
):
    with pytest.raises(ValueError, match="not a secret's name"):
        _ask(operation, temporary, client, held, name=held.reveal())
    with pytest.raises(PermissionError, match="another client's secret"):
        _ask(operation, temporary, other_client, held)
    assert temporary.asked == []


@pytest.mark.parametrize("operation", ["create", "write"])
def test_a_value_that_isnt_a_secrets_value_raises_and_asks_nothing(temporary, client, operation):
    with pytest.raises(ValueError, match="isn't a secret's value"):
        _ask(operation, temporary, client, "made-up-value-as-text")
    assert temporary.asked == []


@pytest.mark.parametrize("operation", OPERATIONS)
def test_a_store_that_raises_couldnt_check_naming_only_the_errors_type(
    temporary, client, held, operation
):
    temporary.reply = RuntimeError(f"made-up failure holding {held.reveal()}")
    answer = _ask(operation, temporary, client, held)
    assert answer.answer is COULDNT_CHECK[operation]
    assert answer.reason == "the store raised RuntimeError"


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("reply", [object(), "done", Create.CREATED, Delete.DELETED])
def test_a_reply_that_isnt_its_answer_couldnt_check(temporary, client, held, operation, reply):
    temporary.reply = reply
    answer = _ask(operation, temporary, client, held)
    assert answer.answer is COULDNT_CHECK[operation]
    assert answer.reason == "the store's reply wasn't an answer"


@pytest.mark.parametrize(
    ("operation", "reply"),
    [
        ("create", CreateAnswer("api_key", Create.CREATED, secret_id=SECRET_ID)),
        ("read", TemporaryReadAnswer("api_key", TemporaryRead.REFUSED, reason="made-up")),
        ("write", WriteAnswer("api_key", Write.WRITTEN)),
        ("delete", DeleteAnswer("api_key", Delete.DELETED)),
    ],
)
def test_an_answer_for_another_name_couldnt_check(temporary, client, held, operation, reply):
    temporary.reply = reply
    answer = _ask(operation, temporary, client, held)
    assert answer.answer is COULDNT_CHECK[operation]
    assert answer.reason == "the store answered for another name"


@pytest.mark.parametrize(
    ("operation", "refused"),
    [
        ("create", CreateAnswer(NAME, Create.REFUSED, reason="the store echoed {}")),
        ("write", WriteAnswer(NAME, Write.REFUSED, reason="the store echoed {}")),
    ],
)
def test_a_reason_that_holds_the_value_sent_couldnt_check(
    temporary, client, held, operation, refused
):
    temporary.reply = replace(refused, reason=refused.reason.format(held.reveal()))
    given = _ask(operation, temporary, client, held)
    assert given.answer is COULDNT_CHECK[operation]
    assert given.reason == "the store's reason held the value"


def test_a_refusal_and_not_there_come_back_as_the_store_gave_them(temporary, client, held):
    temporary.reply = DeleteAnswer(NAME, Delete.NOT_THERE)
    assert delete_temporary(temporary, client, WORK, NAME, SECRET_ID) == temporary.reply
    temporary.reply = CreateAnswer(NAME, Create.REFUSED, reason="a made-up reason")
    assert create_temporary(temporary, client, WORK, NAME, held) == temporary.reply


# The answers.


@pytest.mark.parametrize(
    ("answer", "secret_id", "reason"),
    [
        (Create.CREATED, "", ""),
        (Create.CREATED, SECRET_ID, "a made-up reason"),
        (Create.REFUSED, SECRET_ID, "a made-up reason"),
        (Create.REFUSED, "", ""),
        (Create.COULDNT_CHECK, "", "  "),
        ("created", SECRET_ID, ""),
    ],
)
def test_a_create_answer_holds_an_id_only_when_created_and_a_reason_otherwise(
    answer, secret_id, reason
):
    with pytest.raises(ValueError):
        CreateAnswer(NAME, answer, secret_id=secret_id, reason=reason)


@pytest.mark.parametrize(
    ("answer", "value", "reason"),
    [
        (TemporaryRead.THE_VALUE, None, ""),
        (TemporaryRead.THE_VALUE, "made-up-value-as-text", ""),
        (TemporaryRead.REFUSED, SecretValue("made-up-value"), "a made-up reason"),
        (TemporaryRead.REFUSED, None, ""),
        (TemporaryRead.THE_VALUE, SecretValue("made-up-value"), "a made-up reason"),
        ("the value", SecretValue("made-up-value"), ""),
    ],
)
def test_a_read_by_id_answer_holds_a_value_only_when_it_gives_the_value(answer, value, reason):
    with pytest.raises(ValueError):
        TemporaryReadAnswer(NAME, answer, value=value, reason=reason)


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (Delete.DELETED, "a made-up reason"),
        (Delete.NOT_THERE, "a made-up reason"),
        (Delete.REFUSED, ""),
        (Delete.COULDNT_CHECK, " "),
        ("deleted", ""),
    ],
)
def test_a_delete_answer_gives_a_reason_only_when_refused_or_couldnt_check(answer, reason):
    with pytest.raises(ValueError):
        DeleteAnswer(NAME, answer, reason=reason)


@pytest.mark.parametrize(
    "answer",
    [
        Create.CREATED,
        TemporaryRead.THE_VALUE,
        Delete.NOT_THERE,
        CreateAnswer(NAME, Create.CREATED, secret_id=SECRET_ID),
        TemporaryReadAnswer(NAME, TemporaryRead.REFUSED, reason="a made-up reason"),
        DeleteAnswer(NAME, Delete.DELETED),
    ],
)
def test_an_answer_cant_be_read_as_true_or_false(answer):
    with pytest.raises(TypeError, match="with `is`"):
        bool(answer)


def test_not_there_is_never_deleted():
    assert Delete.NOT_THERE is not Delete.DELETED
    assert DeleteAnswer(NAME, Delete.NOT_THERE) != DeleteAnswer(NAME, Delete.DELETED)
