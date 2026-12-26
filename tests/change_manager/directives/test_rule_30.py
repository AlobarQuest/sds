"""Rule 30 on a change: the form is checked before anything is read or sent, and so is the reply
that says what's in force."""

import copy

import pytest

from sds.change_manager.parts_reading import members_parts_of
from sds.change_manager.reading import NotItsForm
from sds.instance.web.wire import (
    ANSWER,
    BELOW,
    CHANGES,
    DIRECTIVE,
    DIRECTIVES,
    HOUSE_RULES_OFF,
    MEMBER,
    MEMBERS,
    MOST_CHANGES,
    ON,
    ON_OFFER,
    PARTS,
    VERSION_LIMIT,
    VERSION_LIMITS,
)
from tests.change_manager.directives.conftest import A_CHANGE

A_LIMIT = {MEMBER: "member-1", VERSION_LIMIT: "dep-1", ANSWER: "set", BELOW: "8.0.0", CHANGES: "0"}
A_REMOVAL = {name: value for name, value in A_LIMIT.items() if name != BELOW} | {ANSWER: "remove"}


def without(name, fields):
    return {each: value for each, value in fields.items() if each != name}


@pytest.mark.parametrize(
    "fields",
    [
        b"\xff=1",
        *(without(name, A_CHANGE) for name in A_CHANGE),
        *(without(name, A_LIMIT) for name in A_LIMIT),
        A_CHANGE | {BELOW: "8.0.0"},
        A_CHANGE | {VERSION_LIMIT: "dep-1"},
        A_REMOVAL | {BELOW: "8.0.0"},
        A_CHANGE | {"another": "1"},
        A_CHANGE | {ANSWER: "approve"},
        *(
            A_CHANGE | {CHANGES: count}
            for count in (
                "",
                "-1",
                "+1",
                "01",
                "1.0",
                "one",
                "\u0661",
                str(MOST_CHANGES),
                "9" * 5000,
            )
        ),
    ],
)
def test_rule_30_a_body_that_isnt_one_of_the_forms_is_read_no_further(
    browser_of, caller, instance, fields
):
    assert browser_of(caller).post(fields).status_code == 400
    assert instance.sent == []


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"Origin": "https://other.example.test"}, 403),
        ({"Origin": "null"}, 403),
        ({"Cookie": "made-up=1"}, 401),
        ({"Content-Type": "application/json"}, 400),
    ],
)
def test_rule_30_the_origin_the_session_and_the_type_are_checked_first(
    browser_of, caller, instance, headers, status
):
    assert browser_of(caller).post(A_CHANGE, **headers).status_code == status
    assert instance.sent == []


def test_rule_30_a_body_over_the_cap_is_a_413(browser_of, caller, instance):
    assert browser_of(caller).post(b"member=" + b"a" * 200_000).status_code == 413
    assert instance.sent == []


REPLY = {
    MEMBERS: [
        {
            MEMBER: "member-1",
            PARTS: {
                DIRECTIVES: [{DIRECTIVE: "kind-1", ON: True, CHANGES: 1, ON_OFFER: True}],
                VERSION_LIMITS: [{VERSION_LIMIT: "dep-1", BELOW: None, CHANGES: 2}],
                HOUSE_RULES_OFF: [4],
            },
        }
    ]
}


def a_directive(reply):
    return reply[MEMBERS][0][PARTS][DIRECTIVES][0]


def a_limit(reply):
    return reply[MEMBERS][0][PARTS][VERSION_LIMITS][0]


def test_rule_30_a_reply_in_its_form_is_read():
    [member] = members_parts_of(REPLY)
    assert member.parts is not None
    assert member.member == "member-1"
    [directive], [limit] = member.parts.directives, member.parts.version_limits
    assert (directive.directive, directive.on, directive.changes) == ("kind-1", True, 1)
    assert (limit.version_limit, limit.below, limit.changes) == ("dep-1", None, 2)
    assert member.parts.house_rules_off == (4,)


@pytest.mark.parametrize(
    "change",
    [
        lambda reply: reply.update(another=1),
        lambda reply: reply.pop(MEMBERS),
        lambda reply: reply[MEMBERS].append(copy.deepcopy(reply[MEMBERS][0])),
        lambda reply: reply[MEMBERS][0].pop(PARTS),
        lambda reply: reply[MEMBERS][0][PARTS].pop(HOUSE_RULES_OFF),
        lambda reply: reply[MEMBERS][0][PARTS][HOUSE_RULES_OFF].append("5"),
        lambda reply: reply[MEMBERS][0][PARTS][HOUSE_RULES_OFF].append(4),
        lambda reply: reply[MEMBERS][0][PARTS][DIRECTIVES].append(a_directive(reply)),
        lambda reply: reply[MEMBERS][0][PARTS][VERSION_LIMITS].append(a_limit(reply)),
        lambda reply: a_directive(reply).update({CHANGES: 0}),
        lambda reply: a_directive(reply).update({ON: False, CHANGES: -1}),
        lambda reply: a_directive(reply).update({CHANGES: MOST_CHANGES}),
        lambda reply: a_directive(reply).update({CHANGES: True}),
        lambda reply: a_directive(reply).update({ON: None}),
        lambda reply: a_limit(reply).update({CHANGES: 0}),
        lambda reply: a_limit(reply).update({BELOW: 8}),
    ],
)
def test_rule_30_a_reply_that_isnt_in_its_form_is_refused(change):
    reply = copy.deepcopy(REPLY)
    change(reply)
    with pytest.raises(NotItsForm) as refused:
        members_parts_of(reply)
    assert "kind-1" not in str(refused.value)
