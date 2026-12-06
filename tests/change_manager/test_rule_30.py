"""Rule 30, the caller's part: the read's reply comes from outside Change Manager, so it's checked
against its closed form, and each version's fingerprint against its content, before it's used.
Anything else couldn't check."""

import copy
import json

import pytest

from sds.instance.web import wire
from sds.intake.answers import Taken
from sds.record.samples import VERSION_2
from tests.change_manager.conftest import WORK


def read_with(caller, instance, token, body):
    instance.replies(200, body)
    return caller.read(token)


def couldnt(answer):
    return answer.taken is Taken.COULDNT_CHECK and answer.works == () and answer.unread == ()


def changed(body, *path, to):
    """The body with the value at `path` set to `to`, or removed when `to` is `REMOVED`."""
    body = copy.deepcopy(body)
    *above, last = path
    at = body
    for step in above:
        at = at[step]
    if to is REMOVED:
        del at[last]
    else:
        at[last] = to
    return body


REMOVED = object()
VERSION = (wire.WORKS, 0, wire.VERSIONS, 0)

# Every key of the reply's closed form, by where it sits.
KEYS = [
    (wire.WORKS,),
    (wire.UNREAD,),
    (wire.WORKS, 0, wire.WORK),
    (wire.WORKS, 0, wire.MEMBER),
    (wire.WORKS, 0, wire.MEMBER, wire.CLIENT),
    (wire.WORKS, 0, wire.MEMBER, wire.NAME),
    (wire.WORKS, 0, wire.ENTRIES),
    (wire.WORKS, 0, wire.PLACE),
    (wire.WORKS, 0, wire.VERSIONS),
    (*VERSION, wire.NUMBER),
    (*VERSION, wire.CONTENT),
    (*VERSION, wire.FINGERPRINT),
    (*VERSION, wire.MAY_ANSWER),
    (*VERSION, wire.REFUSAL),
]


def test_rule_30_the_reply_as_the_instance_makes_it_is_read(caller, instance, token, read_body):
    answer = read_with(caller, instance, token, read_body)
    assert answer.taken is Taken.STORED
    assert [work.work for work in answer.works] == [WORK]


@pytest.mark.parametrize("path", KEYS)
def test_rule_30_a_missing_key_couldnt_check(caller, instance, token, read_body, path):
    assert couldnt(read_with(caller, instance, token, changed(read_body, *path, to=REMOVED)))


@pytest.mark.parametrize(
    "where", [(), (wire.WORKS, 0), (wire.WORKS, 0, wire.MEMBER), VERSION], ids=str
)
def test_rule_30_an_extra_key_couldnt_check(caller, instance, token, read_body, where):
    body = changed(read_body, *where, "made_up_key", to=1) if where else read_body | {"extra": 1}
    assert couldnt(read_with(caller, instance, token, body))


@pytest.mark.parametrize(
    ("path", "to"),
    [
        ((wire.WORKS,), {}),
        ((wire.UNREAD,), None),
        ((wire.WORKS, 0, wire.WORK), 7),
        ((wire.WORKS, 0, wire.MEMBER), "client-1"),
        ((wire.WORKS, 0, wire.MEMBER, wire.NAME), None),
        ((wire.WORKS, 0, wire.ENTRIES), {}),
        ((wire.WORKS, 0, wire.ENTRIES), ["a row"]),
        ((wire.WORKS, 0, wire.PLACE), "Decide"),
        ((*VERSION, wire.NUMBER), "1"),
        ((*VERSION, wire.NUMBER), True),
        ((*VERSION, wire.NUMBER), 1.0),
        ((*VERSION, wire.CONTENT), "the content"),
        ((*VERSION, wire.FINGERPRINT), None),
        ((*VERSION, wire.MAY_ANSWER), 1),
        ((*VERSION, wire.REFUSAL), 3),
    ],
)
def test_rule_30_a_key_of_the_wrong_type_couldnt_check(
    caller, instance, token, read_body, path, to
):
    assert couldnt(read_with(caller, instance, token, changed(read_body, *path, to=to)))


@pytest.mark.parametrize(
    "place",
    [
        {wire.STAGE: "Decide", wire.ROUND: 1},
        {
            wire.STAGE: "Decide",
            wire.ROUND: True,
            wire.FINISHED: False,
            wire.STOPPED: False,
            wire.CANCELLED: False,
            wire.CLOSED: False,
        },
    ],
)
def test_rule_30_a_place_not_of_its_form_couldnt_check(caller, instance, token, read_body, place):
    body = changed(read_body, wire.WORKS, 0, wire.PLACE, to=place)
    assert couldnt(read_with(caller, instance, token, body))


@pytest.mark.parametrize("unread", [{wire.WORK: "w"}, {wire.WORK: "w", wire.WHY: 1}, "w"])
def test_rule_30_an_unread_work_not_of_its_form_couldnt_check(
    caller, instance, token, read_body, unread
):
    body = changed(read_body, wire.UNREAD, to=[unread])
    assert couldnt(read_with(caller, instance, token, body))


def test_rule_30_content_without_its_parts_couldnt_check(caller, instance, token, read_body):
    body = changed(read_body, *VERSION, wire.CONTENT, "restatement", to=REMOVED)
    assert couldnt(read_with(caller, instance, token, body))


def test_rule_30_a_fingerprint_not_of_the_content_couldnt_check_naming_the_work_and_version(
    caller, instance, token, read_body
):
    body = changed(read_body, *VERSION, wire.CONTENT, to=VERSION_2.content())
    answer = read_with(caller, instance, token, body)
    assert couldnt(answer)
    assert WORK in answer.reason
    assert "version 1" in answer.reason


def test_rule_30_a_fingerprint_with_another_prefix_couldnt_check(
    caller, instance, token, read_body
):
    sha256 = read_body[wire.WORKS][0][wire.VERSIONS][0][wire.FINGERPRINT].split(":")[1]
    body = changed(read_body, *VERSION, wire.FINGERPRINT, to=f"SHA256:{sha256}")
    assert couldnt(read_with(caller, instance, token, body))


@pytest.mark.parametrize("where", [(wire.WORKS, 0, wire.ENTRIES), (*VERSION, wire.CONTENT, "kind")])
def test_rule_30_a_reply_nested_too_deep_couldnt_check(caller, instance, token, read_body, where):
    deep = b"[" * 900 + b"]" * 900
    marked = changed(read_body, *where, to="DEEP")
    body = json.dumps(marked).encode().replace(b'"DEEP"', deep)
    if where[-1] == wire.ENTRIES:
        body = body.replace(deep, b'[{"deep": ' + deep + b"}]")
    assert couldnt(read_with(caller, instance, token, body))
