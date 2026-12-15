"""The landlord caller's ask to place one secret value in one of the client's containers: placed,
refused, or couldn't check."""

import pytest

from sds.identity_and_secrets.landlord_place import (
    LONGEST_SECRET_NAME,
    PLACE_PATH,
    PLACED_STATUS,
    Place,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_STATUS, RESOURCE, Refusal
from sds.identity_and_secrets.landlord_set import NAME_KEY, VALUE_KEY
from sds.identity_and_secrets.placed_file import LARGEST_FILE, CredentialAnswer
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.places import BITWARDEN_TOKEN_FILE, LANDLORD_CREDENTIAL_FILE, WARDENS_STOP_FILE
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, HOST, reply
from tests.identity_and_secrets.landlord.place.conftest import CONTAINER, SECRET_NAME, VALUE

NOT_SECRET_NAMES = [
    "",
    "Change-Manager",
    "-credential",
    "1credential",
    "change_manager",
    "change.manager",
    "../credential",
    "a/b",
    "credential\n",
    "a" * (LONGEST_SECRET_NAME + 1),
    7,
    None,
]


def test_placed_gives_the_container_and_the_secrets_name_and_never_the_value(place):
    answer = place()
    assert answer.answer is Place.PLACED
    assert (answer.container, answer.name) == (CONTAINER, SECRET_NAME)
    assert (answer.refusal, answer.reason) == (None, "")


def test_the_ask_is_one_post_with_exactly_the_three_keys_and_the_credential_in_its_header(
    place, landlord
):
    place()
    [sent] = landlord.sent
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, PLACE_PATH)
    assert sent.json == {RESOURCE: CONTAINER, NAME_KEY: SECRET_NAME, VALUE_KEY: VALUE}
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"


@pytest.mark.parametrize(
    "name", ["a", "change-manager-credential", "a" * LONGEST_SECRET_NAME, "x9-y"]
)
def test_a_secret_name_of_the_contracts_shape_is_sent(place, landlord, name):
    assert place(name=name).name == name
    assert landlord.sent[0].json[NAME_KEY] == name


def test_a_container_not_on_the_clients_list_is_refused(place, landlord):
    answer = place("client-b-app")
    assert answer.answer is Place.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert (answer.container, answer.name) == (None, None)


@pytest.mark.parametrize("container", ["", "Client-A", "client_a", "a/b", 7, None])
def test_a_container_name_of_the_wrong_shape_is_refused_and_nothing_is_read_or_sent(
    place, landlord, placed, container
):
    answer = place(container)
    assert answer.answer is Place.REFUSED
    assert answer.refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize("name", NOT_SECRET_NAMES)
def test_a_secret_name_of_another_shape_raises_and_nothing_is_sent(place, landlord, placed, name):
    with pytest.raises(ValueError) as raised:
        place(name=name)
    assert VALUE not in str(raised.value)
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize(
    "value",
    [VALUE, "", 7, SecretValue("a\udc80b"), SecretValue("x" * (LARGEST_FILE + 1))],
)
def test_a_value_that_isnt_a_non_blank_secret_value_raises_and_nothing_is_sent(
    place, landlord, placed, value
):
    with pytest.raises(ValueError) as raised:
        place(value=value)
    assert VALUE not in str(raised.value)
    assert landlord.sent == []
    assert placed.reads == 0


def test_a_credential_that_cant_be_read_couldnt_check_and_sends_nothing(place, landlord, placed):
    placed.answer = CredentialAnswer(Read.NOT_THERE)
    answer = place()
    assert answer.answer is Place.COULDNT_CHECK
    assert "isn't there" in answer.reason
    assert landlord.sent == []


def test_a_value_that_holds_the_credential_couldnt_check_and_sends_nothing(place, landlord):
    answer = place(value=SecretValue(f"prefix {CREDENTIAL}"))
    assert answer.answer is Place.COULDNT_CHECK
    assert landlord.sent == []


def test_no_answer_couldnt_check(place, landlord):
    landlord.raises = TimeoutError("timed out")
    answer = place()
    assert answer.answer is Place.COULDNT_CHECK
    assert "no answer" in answer.reason


@pytest.mark.parametrize("status", [201, 202, 204, 400, 401, 404, 409, 500, 503])
def test_a_status_the_contract_doesnt_name_couldnt_check(place, landlord, status):
    landlord.answer(reply(status, {RESOURCE: CONTAINER, NAME_KEY: SECRET_NAME}))
    answer = place()
    assert answer.answer is Place.COULDNT_CHECK
    assert str(status) in answer.reason


def test_the_answer_reads_as_three_answers_not_as_true_or_false(place):
    answer = place()
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


def test_the_contracts_statuses_are_the_shared_ones():
    assert (PLACED_STATUS, REFUSED_STATUS) == (200, 403)


@pytest.mark.parametrize(
    "placed_file", [BITWARDEN_TOKEN_FILE, LANDLORD_CREDENTIAL_FILE, WARDENS_STOP_FILE]
)
def test_the_name_of_a_file_the_landlord_places_at_creation_is_refused_and_nothing_is_sent(
    place, landlord, placed, placed_file
):
    with pytest.raises(ValueError):
        place(name=placed_file.name)
    assert landlord.sent == []
    assert placed.reads == 0
