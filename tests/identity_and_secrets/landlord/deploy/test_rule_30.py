"""Rule 30, the deploy ask's part: the landlord's reply is checked whole before it's used.

A start is exactly the contract's two keys, each equal to what was asked: a start for another app
or another commit isn't the start asked for. A refusal is exactly the contract's one key with the
landlord's one reason. Anything else couldn't check, and no part of it is used. The same holds for
the deploy call's reply: it's read whole, about the name and commit asked, before any of it is used.
"""

import pytest

from sds.identity_and_secrets.deploy_call import read_reply
from sds.identity_and_secrets.landlord_deploy import COMMIT_KEY, STARTED_STATUS, Deploy
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
)
from tests.identity_and_secrets.landlord.conftest import MERGED, RESOURCE_NAME, reply
from tests.identity_and_secrets.landlord.deploy.conftest import MARKER, malformed

MALFORMED = malformed(MARKER)


def _started(**changes: object) -> dict[str, object]:
    return {RESOURCE: RESOURCE_NAME, COMMIT_KEY: MERGED} | changes


def _couldnt(deploy, landlord, body: object, status: int = STARTED_STATUS):
    landlord.answer(reply(status, body))
    answer = deploy()
    assert answer.answer is Deploy.COULDNT_CHECK
    assert answer.resource is None
    assert answer.commit is None
    assert answer.refusal is None
    return answer


@pytest.mark.parametrize(
    "body",
    [b"", b"not json", b"[]", b'"text"', b"null", b"{", b"[" * 100_000, b'{"commit": NaN}'],
)
def test_rule_30_a_body_that_isnt_a_json_object_couldnt_check(deploy, landlord, body):
    _couldnt(deploy, landlord, body)


def test_rule_30_an_extra_key_couldnt_check(deploy, landlord):
    _couldnt(deploy, landlord, _started(status="running"))


@pytest.mark.parametrize("missing", [RESOURCE, COMMIT_KEY])
def test_rule_30_a_missing_key_couldnt_check(deploy, landlord, missing):
    body = _started()
    del body[missing]
    _couldnt(deploy, landlord, body)


def test_rule_30_a_key_given_twice_couldnt_check(deploy, landlord):
    given_twice = (
        f'{{"{RESOURCE}": "{RESOURCE_NAME}", "{COMMIT_KEY}": "{MERGED}", '
        f'"{COMMIT_KEY}": "{MERGED}"}}'
    )
    _couldnt(deploy, landlord, given_twice.encode())


@pytest.mark.parametrize(
    "resource", ["client-b-app", RESOURCE_NAME.upper(), f"{RESOURCE_NAME} ", "", 7, None]
)
def test_rule_30_a_start_for_another_name_couldnt_check(deploy, landlord, resource):
    _couldnt(deploy, landlord, _started(**{RESOURCE: resource}))


@pytest.mark.parametrize(
    "commit", ["0" * 40, MERGED.upper(), MERGED[:7], f"{MERGED}\n", "", 7, None, [MERGED]]
)
def test_rule_30_a_start_for_another_commit_couldnt_check(deploy, landlord, commit):
    _couldnt(deploy, landlord, _started(**{COMMIT_KEY: commit}))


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
def test_rule_30_a_403_that_isnt_the_one_refusal_couldnt_check(deploy, landlord, body):
    _couldnt(deploy, landlord, body, REFUSED_STATUS)


@pytest.mark.parametrize("text", MALFORMED.values(), ids=MALFORMED.keys())
def test_rule_30_a_call_reply_of_another_shape_couldnt_check_and_none_of_it_is_used(text):
    answer = read_reply(text, RESOURCE_NAME, MERGED)
    assert answer.answer is Deploy.COULDNT_CHECK
    assert (answer.resource, answer.commit, answer.refusal) == (None, None, None)
