"""Writing one secret's value, by name, into the store that serves one client: the contract."""

from dataclasses import dataclass, field

import pytest

from sds.identity_and_secrets.store import Write, WriteAnswer, write
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.people import Client


@dataclass
class FakeWriter:
    """Answers each write with `reply`, or raises it, and keeps every write it was asked for."""

    client: Client
    reply: object = None
    asked: list[tuple[str, SecretValue]] = field(default_factory=list)

    def write_value(self, name: str, value: SecretValue) -> object:
        self.asked.append((name, value))
        if isinstance(self.reply, BaseException):
            raise self.reply
        if self.reply is None:
            return WriteAnswer(name, Write.WRITTEN)
        return self.reply


@pytest.fixture
def writer(client):
    return FakeWriter(client)


def test_a_value_the_store_takes_is_written(writer, client, held):
    answer = write(writer, client, "database_password", held)
    assert answer == WriteAnswer("database_password", Write.WRITTEN)
    assert writer.asked == [("database_password", held)]


@pytest.mark.parametrize("answer", [Write.REFUSED, Write.COULDNT_CHECK])
def test_the_stores_refusal_or_couldnt_check_comes_back_with_its_reason(
    writer, client, held, answer
):
    writer.reply = WriteAnswer("database_password", answer, reason="a made-up reason")
    assert write(writer, client, "database_password", held) == writer.reply


@pytest.mark.parametrize("reply", [object(), {"answer": "written"}, Write.WRITTEN, "written", ()])
def test_a_reply_that_isnt_an_answer_couldnt_check_and_is_never_written(
    writer, client, held, reply
):
    writer.reply = reply
    answer = write(writer, client, "database_password", held)
    assert answer.answer is Write.COULDNT_CHECK
    assert answer.reason == "the store's reply wasn't an answer"


def test_an_answer_for_another_name_couldnt_check(writer, client, held):
    writer.reply = WriteAnswer("api_key", Write.WRITTEN)
    answer = write(writer, client, "database_password", held)
    assert answer == WriteAnswer(
        "database_password", Write.COULDNT_CHECK, reason="the store answered for another name"
    )


def test_a_store_that_raises_couldnt_check_and_never_repeats_its_message(writer, client, held):
    writer.reply = ConnectionError(f"made-up failure echoing {held.reveal()}")
    answer = write(writer, client, "database_password", held)
    assert answer == WriteAnswer(
        "database_password", Write.COULDNT_CHECK, reason="the store raised ConnectionError"
    )


@pytest.mark.parametrize("answer", [Write.REFUSED, Write.COULDNT_CHECK])
def test_a_reason_that_holds_the_value_couldnt_check_and_never_comes_back(
    writer, client, held, answer
):
    writer.reply = WriteAnswer("database_password", answer, reason=f"echoed {held.reveal()}")
    result = write(writer, client, "database_password", held)
    assert result == WriteAnswer(
        "database_password", Write.COULDNT_CHECK, reason="the store's reason held the value"
    )


def test_another_clients_secret_is_refused_by_name_and_the_store_isnt_asked(
    writer, other_client, held
):
    with pytest.raises(PermissionError, match="database_password is another client's secret"):
        write(writer, other_client, "database_password", held)
    assert writer.asked == []


def test_a_name_of_the_wrong_shape_isnt_repeated_and_the_store_isnt_asked(writer, client, held):
    with pytest.raises(ValueError) as refused:
        write(writer, client, held.reveal(), held)
    assert held.reveal() not in str(refused.value)
    assert writer.asked == []


@pytest.mark.parametrize("value", ["made-up-value-as-text", b"made-up", None])
def test_a_value_that_isnt_a_secrets_value_is_refused_without_repeating_it(writer, client, value):
    with pytest.raises(ValueError, match="isn't a secret's value") as refused:
        write(writer, client, "database_password", value)
    assert "made-up" not in str(refused.value)
    assert writer.asked == []


def test_only_written_gives_no_reason():
    with pytest.raises(ValueError, match="gives a reason"):
        WriteAnswer("a", Write.REFUSED)
    with pytest.raises(ValueError, match="gives a reason"):
        WriteAnswer("a", Write.COULDNT_CHECK, reason="  ")
    with pytest.raises(ValueError, match="gives a reason"):
        WriteAnswer("a", Write.WRITTEN, reason="it worked")


@pytest.mark.parametrize("answer", ["written", None, True])
def test_a_write_answer_is_one_of_three(answer):
    with pytest.raises(ValueError, match="not an answer"):
        WriteAnswer("a", answer)


@pytest.mark.parametrize(("name", "reason"), [(None, ""), ("a", None)])
def test_a_write_answers_name_and_reason_are_text(name, reason):
    with pytest.raises(ValueError, match="are text"):
        WriteAnswer(name, Write.WRITTEN, reason=reason)


def test_a_write_answer_isnt_read_as_true_or_false(writer, client, held):
    answer = write(writer, client, "database_password", held)
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)
