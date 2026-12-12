"""The landlord caller's ask to set one named variable of one of the client's apps: set, refused,
or couldn't check."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    CredentialAnswer,
    Refusal,
)
from sds.identity_and_secrets.landlord_set import (
    LONGEST_VARIABLE_NAME,
    NAME_KEY,
    SET_PATH,
    SET_STATUS,
    VALUE_KEY,
    SetAnswer,
    SetVariable,
)
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, HOST, RESOURCE_NAME, reply
from tests.identity_and_secrets.landlord.set.conftest import VALUE, VARIABLE

NOT_VARIABLE_NAMES = [
    "",
    "1APP",
    "APP-GREETING",
    "APP GREETING",
    "APP.GREETING",
    "APP_GREETING\n",
    " APP_GREETING",
    "APPÉ",
    "A" * (LONGEST_VARIABLE_NAME + 1),
    7,
    None,
    b"APP_GREETING",
]
NOT_VALUES = ["", " ", "\n\t", "a\udc80b", "\ud800", 7, None, b"value"]


def test_set_gives_the_name_and_the_variable_asked_for_and_never_the_value(set_variable):
    answer = set_variable()
    assert answer.answer is SetVariable.SET
    assert (answer.resource, answer.name) == (RESOURCE_NAME, VARIABLE)
    assert answer.refusal is None
    assert answer.reason == ""
    assert VALUE not in repr(answer)


def test_the_ask_is_one_post_with_exactly_the_three_keys_and_the_credential_in_its_header(
    set_variable, landlord
):
    set_variable()
    [sent] = landlord.sent
    assert (sent.method, sent.host, sent.path) == ("POST", HOST, SET_PATH)
    assert sent.json == {RESOURCE: RESOURCE_NAME, NAME_KEY: VARIABLE, VALUE_KEY: VALUE}
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"


@pytest.mark.parametrize("name", ["_", "a", "A" * LONGEST_VARIABLE_NAME, "_App_9", "DATABASE_URL"])
def test_a_variable_name_of_the_contracts_shape_is_sent(set_variable, landlord, name):
    assert set_variable(name=name).name == name
    assert landlord.sent[0].json[NAME_KEY] == name


@pytest.mark.parametrize("value", ["x", " padded ", "línea\nnueva", "🙂", "0"])
def test_any_non_blank_text_utf8_can_encode_is_sent_as_it_is(set_variable, landlord, value):
    assert set_variable(value=value).answer is SetVariable.SET
    assert landlord.sent[0].json[VALUE_KEY] == value


def test_a_name_not_on_the_clients_list_is_refused(set_variable, landlord):
    answer = set_variable("client-b-app")
    assert answer.answer is SetVariable.REFUSED
    assert answer.refusal is Refusal.NOT_ON_THE_LIST
    assert (answer.resource, answer.name) == (None, None)
    assert len(landlord.sent) == 1


@pytest.mark.parametrize(
    "resource", ["", "Client-A-App", "-client-a", "client_a", "client-a/app", "a" * 64, 7, None]
)
def test_a_name_of_the_wrong_shape_is_refused_and_nothing_is_read_or_sent(
    set_variable, landlord, placed, resource
):
    answer = set_variable(resource)
    assert answer.answer is SetVariable.REFUSED
    assert answer.refusal is Refusal.NOT_A_NAME
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize("name", NOT_VARIABLE_NAMES)
def test_a_variable_name_of_another_shape_raises_without_repeating_it_and_nothing_is_sent(
    set_variable, landlord, placed, name
):
    with pytest.raises(ValueError) as raised:
        set_variable(name=name)
    assert VALUE not in str(raised.value)
    if isinstance(name, str) and name:
        assert name not in str(raised.value)
    assert landlord.sent == []
    assert placed.reads == 0


@pytest.mark.parametrize("value", NOT_VALUES)
def test_a_value_that_isnt_non_blank_utf8_text_raises_without_repeating_it_and_nothing_is_sent(
    set_variable, landlord, placed, value
):
    with pytest.raises(ValueError) as raised:
        set_variable(value=value)
    assert VARIABLE not in str(raised.value)
    if isinstance(value, str) and value.strip():
        assert value not in str(raised.value)
    assert landlord.sent == []
    assert placed.reads == 0


def test_a_bad_variable_raises_even_with_a_bad_name(set_variable, landlord):
    with pytest.raises(ValueError):
        set_variable("Not A Name", "1BAD", VALUE)
    with pytest.raises(ValueError):
        set_variable("Not A Name", VARIABLE, " ")
    assert landlord.sent == []


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        (CredentialAnswer(Read.NOT_THERE), "isn't there"),
        (CredentialAnswer(Read.COULDNT_CHECK, reason="the file can't be read"), "couldn't be read"),
        ("not an answer", "isn't an answer"),
    ],
)
def test_a_credential_that_isnt_the_value_couldnt_check_and_sends_nothing(
    set_variable, landlord, placed, answer, says
):
    placed.answer = answer
    result = set_variable()
    assert result.answer is SetVariable.COULDNT_CHECK
    assert says in result.reason
    assert landlord.sent == []


def test_a_credential_source_that_raises_couldnt_check_naming_only_the_type(
    set_variable, landlord, placed
):
    placed.raises = OSError("the placed file at /a/made-up/path")
    result = set_variable()
    assert result.answer is SetVariable.COULDNT_CHECK
    assert "OSError" in result.reason
    assert "made-up/path" not in result.reason
    assert landlord.sent == []


def test_no_answer_couldnt_check(set_variable, landlord):
    landlord.raises = TimeoutError("timed out")
    result = set_variable()
    assert result.answer is SetVariable.COULDNT_CHECK
    assert "no answer" in result.reason
    assert len(landlord.sent) == 1


def test_the_guard_refusing_a_body_that_holds_the_credential_couldnt_check(set_variable, landlord):
    result = set_variable(CREDENTIAL)
    assert result.answer is SetVariable.COULDNT_CHECK
    assert "the guard refused" in result.reason
    assert landlord.sent == []


def test_a_value_that_holds_the_credential_couldnt_check_and_sends_nothing(set_variable, landlord):
    result = set_variable(value=f"prefix {CREDENTIAL}")
    assert result.answer is SetVariable.COULDNT_CHECK
    assert "holds the landlord credential" in result.reason
    assert landlord.sent == []


@pytest.mark.parametrize("status", [201, 202, 204, 400, 401, 404, 409, 429, 500, 503])
def test_a_status_the_contract_doesnt_name_couldnt_check(set_variable, landlord, status):
    landlord.answer(reply(status, {RESOURCE: RESOURCE_NAME, NAME_KEY: VARIABLE}))
    result = set_variable()
    assert result.answer is SetVariable.COULDNT_CHECK
    assert str(status) in result.reason
    assert (result.resource, result.name) == (None, None)


def test_the_refusal_is_the_one_the_contract_gives(set_variable, landlord):
    landlord.answer(reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}))
    assert set_variable().refusal is Refusal.NOT_ON_THE_LIST


def test_a_set_echoed_exactly_in_any_order_is_set(set_variable, landlord):
    landlord.answer(reply(SET_STATUS, {NAME_KEY: VARIABLE, RESOURCE: RESOURCE_NAME}))
    assert set_variable().answer is SetVariable.SET


def test_an_answer_is_never_read_as_true_or_false(set_variable):
    with pytest.raises(TypeError):
        bool(set_variable())
    with pytest.raises(TypeError):
        bool(SetVariable.SET)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": "set", "resource": RESOURCE_NAME, "name": VARIABLE},
        {"answer": SetVariable.SET},
        {"answer": SetVariable.SET, "resource": RESOURCE_NAME},
        {"answer": SetVariable.SET, "name": VARIABLE},
        {"answer": SetVariable.SET, "resource": "Not A Name", "name": VARIABLE},
        {"answer": SetVariable.SET, "resource": RESOURCE_NAME, "name": "1BAD"},
        {"answer": SetVariable.SET, "resource": RESOURCE_NAME, "name": VARIABLE, "reason": "x"},
        {
            "answer": SetVariable.SET,
            "resource": RESOURCE_NAME,
            "name": VARIABLE,
            "refusal": Refusal.NOT_A_NAME,
        },
        {"answer": SetVariable.REFUSED},
        {"answer": SetVariable.REFUSED, "refusal": "not_a_name"},
        {"answer": SetVariable.REFUSED, "refusal": Refusal.NOT_A_NAME, "name": VARIABLE},
        {"answer": SetVariable.REFUSED, "refusal": Refusal.NOT_A_NAME, "reason": "x"},
        {"answer": SetVariable.COULDNT_CHECK},
        {"answer": SetVariable.COULDNT_CHECK, "reason": " "},
        {"answer": SetVariable.COULDNT_CHECK, "reason": 7},
        {"answer": SetVariable.COULDNT_CHECK, "reason": "x", "resource": RESOURCE_NAME},
        {"answer": SetVariable.COULDNT_CHECK, "reason": "x", "refusal": Refusal.NOT_ON_THE_LIST},
    ],
)
def test_an_answer_holds_only_what_its_kind_gives(fields: dict[str, Any]):
    with pytest.raises(ValueError):
        SetAnswer(**fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"answer": SetVariable.SET, "resource": RESOURCE_NAME, "name": VARIABLE},
        {"answer": SetVariable.REFUSED, "refusal": Refusal.NOT_ON_THE_LIST},
        {"answer": SetVariable.COULDNT_CHECK, "reason": "the landlord gave no answer"},
    ],
)
def test_each_kind_of_answer_can_be_made_with_what_it_gives(fields: dict[str, Any]):
    assert SetAnswer(**fields).answer is fields["answer"]
