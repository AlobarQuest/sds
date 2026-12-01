import pytest

from sds.identity_and_secrets.store import Read, StoreAnswer, read


def test_a_stored_secret_is_read_as_its_value(store, client, held):
    answer = read(store, client, "database_password")
    assert answer.answer is Read.THE_VALUE
    assert answer.value == held


def test_a_secret_that_isnt_stored_is_not_there(store, client):
    answer = read(store, client, "unused_token")
    assert answer.answer is Read.NOT_THERE
    assert answer.value is None


def test_a_store_that_couldnt_check_says_so(store, client):
    answer = read(store, client, "never_listed")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason


@pytest.mark.parametrize("reply", [object(), {"answer": "not there"}, Read.NOT_THERE, ()])
def test_a_reply_that_isnt_an_answer_couldnt_check_and_is_never_not_there(store, client, reply):
    store.replies["database_password"] = reply
    answer = read(store, client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None


def test_another_clients_secret_is_refused_by_name(store, other_client):
    with pytest.raises(PermissionError, match="database_password is another client's secret"):
        read(store, other_client, "database_password")


@pytest.mark.parametrize("client", [None, "Client A"])
def test_a_read_names_a_client(store, client):
    with pytest.raises(PermissionError):
        read(store, client, "database_password")


def test_a_name_of_the_wrong_shape_isnt_repeated(store, client, held):
    with pytest.raises(ValueError) as refused:
        read(store, client, held.reveal())
    assert held.reveal() not in str(refused.value)


def test_only_the_value_holds_a_value(held):
    with pytest.raises(ValueError, match="only the value"):
        StoreAnswer("a", Read.THE_VALUE)
    with pytest.raises(ValueError, match="only the value"):
        StoreAnswer("a", Read.NOT_THERE, value=held)
    with pytest.raises(ValueError, match="only the value"):
        StoreAnswer("a", Read.THE_VALUE, value=held.reveal())


@pytest.mark.parametrize("answer", [Read.NOT_THERE, Read.COULDNT_CHECK])
@pytest.mark.parametrize("value", ["made-up-plaintext", b"made-up", 0, ""])
def test_no_other_answer_holds_anything_as_a_value(answer, value):
    reason = "a reason" if answer is Read.COULDNT_CHECK else ""
    with pytest.raises(ValueError, match="only the value"):
        StoreAnswer("a", answer, value=value, reason=reason)


def test_only_couldnt_check_gives_a_reason(held):
    with pytest.raises(ValueError, match="gives a reason"):
        StoreAnswer("a", Read.COULDNT_CHECK)
    with pytest.raises(ValueError, match="gives a reason"):
        StoreAnswer("a", Read.NOT_THERE, reason="nothing there")
    with pytest.raises(ValueError, match="gives a reason"):
        StoreAnswer("a", Read.THE_VALUE, value=held, reason="found")


@pytest.mark.parametrize("answer", ["not there", None, True])
def test_an_answer_is_one_of_three(answer):
    with pytest.raises(ValueError, match="not an answer"):
        StoreAnswer("a", answer)


def test_an_answer_isnt_read_as_true_or_false(store, client):
    answer = read(store, client, "unused_token")
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


class FailingStore:
    def __init__(self, client, message):
        self.client = client
        self.message = message

    def look_up(self, name):
        raise ConnectionError(self.message)


def test_a_store_that_raises_couldnt_check_and_never_repeats_its_message(client, held):
    answer = read(FailingStore(client, held.reveal()), client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert held.reveal() not in answer.reason
    assert "ConnectionError" in answer.reason


@pytest.mark.parametrize(("name", "reason"), [(None, ""), ("a", None)])
def test_an_answers_name_and_reason_are_text(name, reason):
    with pytest.raises(ValueError, match="are text"):
        StoreAnswer(name, Read.NOT_THERE, reason=reason)
