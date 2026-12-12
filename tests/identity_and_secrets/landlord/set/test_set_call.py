"""The landlord's set as a call: the ask and the reply both ways, for each of the set's answers,
and a couldn't check in fixed words for each reply of another shape."""

import json
import secrets

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE
from sds.identity_and_secrets.landlord_set import SetAnswer, SetVariable
from sds.identity_and_secrets.set_call import (
    COULDNT_SET,
    REASONS,
    ask,
    asked,
    read_reply,
    reply,
)
from tests.identity_and_secrets.landlord.conftest import RESOURCE_NAME
from tests.identity_and_secrets.landlord.set.conftest import (
    ANSWERS,
    MARKER,
    OTHER_VARIABLE,
    VALUE,
    VARIABLE,
    malformed,
)

MALFORMED = malformed(MARKER)
NOT_NAMES = ["", RESOURCE_NAME.upper(), f"{RESOURCE_NAME} ", "-app", None, 7]
NOT_VARIABLES = ["", "1APP", "APP-GREETING", f"{VARIABLE}\n", "A" * 129, None, 7]
NOT_VALUES = ["", " ", "\ud800", None, 7, b"value"]


def test_a_call_to_the_landlord_is_a_call_to_the_secret_store_module():
    assert MODULE == "secret-store"


def test_the_ask_comes_back_as_its_name_variable_and_value():
    resource = f"app-{secrets.token_hex(4)}"
    name = f"V_{secrets.token_hex(4)}"
    value = f"{secrets.token_hex(8)} with spaces, ünïcode 🙂"
    assert asked(ask(resource, name, value)) == (resource, name, value)


def test_the_ask_holds_exactly_the_name_the_variable_and_the_value():
    assert json.loads(ask(RESOURCE_NAME, VARIABLE, VALUE)) == {
        "resource": RESOURCE_NAME,
        "name": VARIABLE,
        "value": VALUE,
    }


@pytest.mark.parametrize("resource", NOT_NAMES)
def test_an_ask_names_only_a_landlord_name(resource):
    with pytest.raises(ValueError):
        ask(resource, VARIABLE, VALUE)


@pytest.mark.parametrize("name", NOT_VARIABLES)
def test_an_ask_names_only_a_variable_name(name):
    with pytest.raises(ValueError) as raised:
        ask(RESOURCE_NAME, name, VALUE)
    assert VALUE not in str(raised.value)


@pytest.mark.parametrize("value", NOT_VALUES)
def test_an_ask_holds_only_non_blank_utf8_text(value):
    with pytest.raises(ValueError) as raised:
        ask(RESOURCE_NAME, VARIABLE, value)
    assert VARIABLE not in str(raised.value)


def _asking(**changed: object) -> str:
    return json.dumps({"resource": RESOURCE_NAME, "name": VARIABLE, "value": MARKER} | changed)


@pytest.mark.parametrize(
    "text",
    [
        None,
        ask(RESOURCE_NAME, VARIABLE, MARKER).encode(),
        "",
        f"not json {MARKER}",
        json.dumps([MARKER]),
        json.dumps({"resource": RESOURCE_NAME, "name": VARIABLE}),
        _asking(detail=MARKER),
        _asking(resource=f"{MARKER} !"),
        _asking(name=f"{MARKER} !"),
        _asking(resource=[MARKER]),
        _asking(name=[MARKER]),
        _asking(value=[MARKER]),
        _asking(value=" "),
        _asking(value="\ud800"),
        ask(RESOURCE_NAME, VARIABLE, MARKER)[:-1] + f',"value":"{MARKER}"}}',
    ],
)
def test_an_ask_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError) as refused:
        asked(text)
    assert MARKER not in str(refused.value)


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_each_answer_comes_back_as_it_was(answer):
    read = read_reply(reply(RESOURCE_NAME, VARIABLE, answer), RESOURCE_NAME, VARIABLE)
    assert (read.answer, read.resource, read.name, read.refusal) == (
        answer.answer,
        answer.resource,
        answer.name,
        answer.refusal,
    )


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
def test_a_reply_holds_the_name_the_variable_the_answer_and_a_refusals_value(answer):
    refused = {} if answer.refusal is None else {"refused": answer.refusal.value}
    assert (
        json.loads(reply(RESOURCE_NAME, VARIABLE, answer))
        == {"resource": RESOURCE_NAME, "name": VARIABLE, "answer": answer.answer.value} | refused
    )


def test_couldnt_check_comes_back_with_the_fixed_reason():
    read = read_reply(
        reply(RESOURCE_NAME, VARIABLE, ANSWERS["couldn't check"]), RESOURCE_NAME, VARIABLE
    )
    assert read == SetAnswer(SetVariable.COULDNT_CHECK, reason=COULDNT_SET)


def test_the_same_answer_gives_the_same_text():
    one = SetAnswer(SetVariable.COULDNT_CHECK, reason="one reason")
    other = SetAnswer(SetVariable.COULDNT_CHECK, reason="another reason")
    assert reply(RESOURCE_NAME, VARIABLE, one) == reply(RESOURCE_NAME, VARIABLE, other)


@pytest.mark.parametrize("answer", [None, "set", SetVariable.SET, {"answer": "set"}])
def test_a_reply_holds_only_a_sets_answer(answer):
    with pytest.raises(ValueError):
        reply(RESOURCE_NAME, VARIABLE, answer)


@pytest.mark.parametrize(
    "answer",
    [
        SetAnswer(SetVariable.SET, resource="client-b-app", name=VARIABLE),
        SetAnswer(SetVariable.SET, resource=RESOURCE_NAME, name=OTHER_VARIABLE),
    ],
)
def test_a_set_reply_is_for_the_name_and_variable_asked(answer):
    with pytest.raises(ValueError):
        reply(RESOURCE_NAME, VARIABLE, answer)


@pytest.mark.parametrize(
    ("resource", "name"), [*((each, VARIABLE) for each in NOT_NAMES), (RESOURCE_NAME, "1APP")]
)
def test_a_reply_and_its_read_name_only_a_landlord_name_and_a_variable(resource, name):
    with pytest.raises(ValueError):
        reply(resource, name, ANSWERS["couldn't check"])
    with pytest.raises(ValueError):
        read_reply(reply(RESOURCE_NAME, VARIABLE, ANSWERS["set"]), resource, name)


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_a_reply_of_another_shape_couldnt_check_in_fixed_words(text):
    read = read_reply(text, RESOURCE_NAME, VARIABLE)
    assert read.answer is SetVariable.COULDNT_CHECK
    assert read.reason in REASONS
    assert MARKER not in read.reason


@pytest.mark.parametrize("answer", ANSWERS.values(), ids=ANSWERS.keys())
@pytest.mark.parametrize(
    ("resource", "name"), [("client-b-app", VARIABLE), (RESOURCE_NAME, OTHER_VARIABLE)]
)
def test_a_reply_about_another_app_or_variable_couldnt_check(answer, resource, name):
    text = reply(resource, name, _about(answer, resource, name))
    read = read_reply(text, RESOURCE_NAME, VARIABLE)
    assert read.answer is SetVariable.COULDNT_CHECK
    assert read.reason in REASONS


def _about(answer: SetAnswer, resource: str, name: str) -> SetAnswer:
    if answer.answer is SetVariable.SET:
        return SetAnswer(SetVariable.SET, resource=resource, name=name)
    return answer
