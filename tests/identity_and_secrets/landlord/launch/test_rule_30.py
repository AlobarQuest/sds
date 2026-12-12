"""Rule 30, the launch asks' part: the landlord's reply is checked whole before it's used.

Started is exactly the contract's five keys: the work, round, and number each equal to what was
asked, of the same kind; the launch a name of the landlord's shape; and the expiry ISO 8601 with a
zone, after the time asked and no later than the time limit plus the allowance after it. Ended is
exactly the three asked. Removed and already gone are exactly the launch asked. A refusal is exactly
the landlord's one. Anything else couldn't check, and no part of it is used. The launch call's
replies are read whole, about the launch asked, before any of it is used.
"""

from datetime import timedelta

import pytest

from sds.identity_and_secrets.landlord_launch import (
    ENDED_STATUS,
    EXPIRY_ALLOWANCE,
    REMOVE_STATUS,
    START_STATUS,
    Remove,
    Start,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS, Refusal
from sds.identity_and_secrets.launch_call import read_remove_reply, read_start_reply
from tests.identity_and_secrets.landlord.conftest import NOW, reply
from tests.identity_and_secrets.landlord.launch.conftest import (
    ASKED,
    EXPIRY,
    LAUNCH,
    MARKER,
    NUMBER,
    OTHER_LAUNCH,
    ROUND,
    TIME_LIMIT_S,
    WORK,
    malformed_remove,
    malformed_start,
    started_body,
)

NAMES = {"work": WORK, "round": ROUND, "number": NUMBER}
LATEST = NOW + timedelta(seconds=TIME_LIMIT_S) + EXPIRY_ALLOWANCE
NOT_JSON_OBJECTS = [b"", b"not json", b"[]", b'"text"', b"null", b"{", b"[" * 100_000]


def _start_couldnt(start, landlord, body: object, status: int = START_STATUS) -> None:
    landlord.answer(reply(status, body))
    answer = start()
    assert answer.answer is Start.COULDNT_CHECK
    assert (answer.launch, answer.expires_at, answer.refusal) == (None, None, None)


def _remove_couldnt(remove, landlord, body: object, status: int = REMOVE_STATUS) -> None:
    landlord.answer(reply(status, body))
    answer = remove()
    assert answer.answer is Remove.COULDNT_CHECK
    assert (answer.launch, answer.refusal) == (None, None)


@pytest.mark.parametrize("status", [START_STATUS, ENDED_STATUS])
@pytest.mark.parametrize("body", [*NOT_JSON_OBJECTS, b'{"round": NaN}'])
def test_rule_30_a_start_body_that_isnt_a_json_object_couldnt_check(start, landlord, body, status):
    _start_couldnt(start, landlord, body, status)


def test_rule_30_a_started_reply_with_an_extra_key_couldnt_check(start, landlord):
    _start_couldnt(start, landlord, started_body(detail="x"))


@pytest.mark.parametrize("missing", ["launch", "work", "round", "number", "expires_at"])
def test_rule_30_a_started_reply_missing_a_key_couldnt_check(start, landlord, missing):
    body = started_body()
    del body[missing]
    _start_couldnt(start, landlord, body)


def test_rule_30_a_started_reply_naming_a_key_twice_couldnt_check(start, landlord):
    text = reply(START_STATUS, started_body()).body[:-1] + f', "work": "{WORK}"}}'.encode()
    _start_couldnt(start, landlord, text)


@pytest.mark.parametrize(
    "changed",
    [
        {"work": "work-other"},
        {"work": [WORK]},
        {"round": ROUND + 1},
        {"round": float(ROUND)},
        {"round": str(ROUND)},
        {"number": NUMBER + 1},
        {"number": True},
        {"number": None},
    ],
)
def test_rule_30_a_started_reply_about_another_work_round_or_number_couldnt_check(
    start, landlord, changed
):
    _start_couldnt(start, landlord, started_body(**changed))


@pytest.mark.parametrize(
    "launch", ["", "Launch-1", "launch_1", "a/launch", "a" * 64, f"{LAUNCH} ", 7, None, [LAUNCH]]
)
def test_rule_30_a_started_launch_name_of_another_shape_couldnt_check(start, landlord, launch):
    _start_couldnt(start, landlord, started_body(launch=launch))


@pytest.mark.parametrize(
    "expires_at",
    [
        EXPIRY.replace(tzinfo=None).isoformat(),
        "tomorrow",
        "",
        7,
        None,
        NOW.isoformat(),
        (NOW - timedelta(seconds=1)).isoformat(),
        (LATEST + timedelta(seconds=1)).isoformat(),
    ],
    ids=[
        "without a zone",
        "not a time",
        "empty",
        "a number",
        "null",
        "at the time asked",
        "before the time asked",
        "past the limit plus the allowance",
    ],
)
def test_rule_30_a_started_expiry_not_within_the_contracts_bounds_couldnt_check(
    start, landlord, expires_at
):
    _start_couldnt(start, landlord, started_body(expires_at=expires_at))


@pytest.mark.parametrize(
    "body",
    [
        NAMES | {"launch": LAUNCH},
        NAMES | {"work": "work-other"},
        NAMES | {"round": ROUND + 1},
        NAMES | {"number": NUMBER + 1},
        NAMES | {"number": float(NUMBER)},
        {"work": WORK, "round": ROUND},
        started_body(),
        {},
    ],
)
def test_rule_30_an_ended_reply_not_exactly_the_launch_asked_couldnt_check(start, landlord, body):
    _start_couldnt(start, landlord, body, ENDED_STATUS)


@pytest.mark.parametrize(
    "body",
    [
        {REFUSED_KEY: Refusal.NOT_A_NAME.value},
        {REFUSED_KEY: "not_allowed"},
        {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value, "detail": "x"},
        {},
        b"forbidden",
    ],
)
def test_rule_30_a_403_that_isnt_the_one_refusal_couldnt_check(start, remove, landlord, body):
    _start_couldnt(start, landlord, body, REFUSED_STATUS)
    _remove_couldnt(remove, landlord, body, REFUSED_STATUS)


@pytest.mark.parametrize("status", [REMOVE_STATUS, ENDED_STATUS])
@pytest.mark.parametrize(
    "body",
    [
        *NOT_JSON_OBJECTS,
        b'{"launch": NaN}',
        f'{{"launch": "{LAUNCH}", "launch": "{LAUNCH}"}}'.encode(),
        {"launch": OTHER_LAUNCH},
        {"launch": LAUNCH.upper()},
        {"launch": [LAUNCH]},
        {"launch": LAUNCH, "detail": "x"},
        {},
    ],
)
def test_rule_30_a_remove_reply_not_exactly_the_launch_asked_couldnt_check(
    remove, landlord, status, body
):
    _remove_couldnt(remove, landlord, body, status)


MALFORMED_START = malformed_start(MARKER)
MALFORMED_REMOVE = malformed_remove(MARKER)


@pytest.mark.parametrize("text", MALFORMED_START.values(), ids=MALFORMED_START.keys())
def test_rule_30_a_start_call_reply_of_another_shape_couldnt_check_and_none_of_it_is_used(text):
    answer = read_start_reply(text, ASKED)
    assert answer.answer is Start.COULDNT_CHECK
    assert (answer.launch, answer.expires_at, answer.refusal) == (None, None, None)


@pytest.mark.parametrize("text", MALFORMED_REMOVE.values(), ids=MALFORMED_REMOVE.keys())
def test_rule_30_a_remove_call_reply_of_another_shape_couldnt_check_and_none_of_it_is_used(text):
    answer = read_remove_reply(text, LAUNCH)
    assert answer.answer is Remove.COULDNT_CHECK
    assert (answer.launch, answer.refusal) == (None, None)


def test_rule_30_the_started_expiry_read_is_the_one_the_landlord_gave(start):
    assert start().expires_at == EXPIRY
