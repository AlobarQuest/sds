"""Rule 25, the secret store's part: a read acts only on the one secret it names."""

import pytest

from sds.identity_and_secrets.store import Read, StoreAnswer, read


def test_rule_25_a_read_asks_the_store_for_the_one_name_only(store, client):
    read(store, client, "database_password")
    assert store.asked == ["database_password"]


def test_rule_25_an_answer_for_another_name_is_never_used(store, client, other_held):
    store.replies["database_password"] = StoreAnswer(
        "unused_token", Read.THE_VALUE, value=other_held
    )
    answer = read(store, client, "database_password")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert answer.name == "database_password"


@pytest.mark.parametrize("name", ["../database_password", "a/b", "a.b", "", "Database_Password"])
def test_rule_25_a_name_of_the_wrong_shape_asks_the_store_nothing(store, client, name):
    with pytest.raises(ValueError, match="secret's name"):
        read(store, client, name)
    assert store.asked == []


def test_rule_25_another_clients_secret_asks_the_store_nothing(store, other_client):
    with pytest.raises(PermissionError):
        read(store, other_client, "database_password")
    assert store.asked == []
