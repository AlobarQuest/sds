"""Rule 30, the set ask's part: the landlord's reply is checked whole before it's used.

A set is exactly the contract's two keys, each equal to what was asked: a set of another app's
variable, or of another variable, isn't the set asked for, and the landlord never echoes the value.
A refusal is exactly the contract's one key with the landlord's one reason. Anything else couldn't
check, and no part of it is used. The same holds for the set call's reply: it's read whole, about
the name and variable asked, before any of it is used.
"""

import pytest

from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
)
from sds.identity_and_secrets.landlord_set import NAME_KEY, SET_STATUS, VALUE_KEY, SetVariable
from sds.identity_and_secrets.set_call import read_reply
from tests.identity_and_secrets.landlord.conftest import RESOURCE_NAME, reply
from tests.identity_and_secrets.landlord.set.conftest import (
    MARKER,
    OTHER_VARIABLE,
    VALUE,
    VARIABLE,
    malformed,
)

MALFORMED = malformed(MARKER)


def _set(**changes: object) -> dict[str, object]:
    return {RESOURCE: RESOURCE_NAME, NAME_KEY: VARIABLE} | changes


def _couldnt(set_variable, landlord, body: object, status: int = SET_STATUS):
    landlord.answer(reply(status, body))
    answer = set_variable()
    assert answer.answer is SetVariable.COULDNT_CHECK
    assert (answer.resource, answer.name, answer.refusal) == (None, None, None)
    return answer


@pytest.mark.parametrize(
    "body",
    [b"", b"not json", b"[]", b'"text"', b"null", b"{", b"[" * 100_000, b'{"name": NaN}'],
)
def test_rule_30_a_body_that_isnt_a_json_object_couldnt_check(set_variable, landlord, body):
    _couldnt(set_variable, landlord, body)


def test_rule_30_an_extra_key_couldnt_check(set_variable, landlord):
    _couldnt(set_variable, landlord, _set(status="done"))


def test_rule_30_a_set_that_echoes_the_value_couldnt_check(set_variable, landlord):
    _couldnt(set_variable, landlord, _set(**{VALUE_KEY: VALUE}))


@pytest.mark.parametrize("missing", [RESOURCE, NAME_KEY])
def test_rule_30_a_missing_key_couldnt_check(set_variable, landlord, missing):
    body = _set()
    del body[missing]
    _couldnt(set_variable, landlord, body)


def test_rule_30_a_key_given_twice_couldnt_check(set_variable, landlord):
    given_twice = (
        f'{{"{RESOURCE}": "{RESOURCE_NAME}", "{NAME_KEY}": "{VARIABLE}", '
        f'"{NAME_KEY}": "{VARIABLE}"}}'
    )
    _couldnt(set_variable, landlord, given_twice.encode())


@pytest.mark.parametrize(
    "resource", ["client-b-app", RESOURCE_NAME.upper(), f"{RESOURCE_NAME} ", "", 7, None]
)
def test_rule_30_a_set_for_another_name_couldnt_check(set_variable, landlord, resource):
    _couldnt(set_variable, landlord, _set(**{RESOURCE: resource}))


@pytest.mark.parametrize(
    "name",
    [OTHER_VARIABLE, VARIABLE.lower(), f"{VARIABLE}\n", f" {VARIABLE}", "", 7, None, [VARIABLE]],
)
def test_rule_30_a_set_of_another_variable_couldnt_check(set_variable, landlord, name):
    _couldnt(set_variable, landlord, _set(**{NAME_KEY: name}))


@pytest.mark.parametrize(
    "body",
    [
        {REFUSED_KEY: Refusal.NOT_A_NAME.value},
        {REFUSED_KEY: "not_allowed"},
        {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value, "detail": "x"},
        {"error": Refusal.NOT_ON_THE_LIST.value},
        {},
        b"forbidden",
    ],
)
def test_rule_30_a_403_that_isnt_the_one_refusal_couldnt_check(set_variable, landlord, body):
    _couldnt(set_variable, landlord, body, REFUSED_STATUS)


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_rule_30_a_call_reply_of_another_shape_couldnt_check_and_none_of_it_is_used(text):
    answer = read_reply(text, RESOURCE_NAME, VARIABLE)
    assert answer.answer is SetVariable.COULDNT_CHECK
    assert (answer.resource, answer.name, answer.refusal) == (None, None, None)
