"""Rule 30 on the client's change and the Warden's switch: the form is checked before anything is
read or sent, and so is the reply that says what's in force."""

import copy

import pytest

from sds.change_manager.parts_reading import members_parts_of, wardens_parts_of
from sds.change_manager.reading import NotItsForm
from sds.instance.web.wire import (
    ANSWER,
    AT,
    BELOW,
    CHANGES,
    DIRECTIVE,
    DIRECTIVES,
    HOUSE_RULE,
    HOUSE_RULES,
    HOUSE_RULES_OFF,
    MEMBER,
    MEMBERS,
    MOST_CHANGES,
    ON,
    ON_OFFER,
    PARTS,
    REASON,
    VERSION_LIMIT,
    VERSION_LIMITS,
)
from tests.change_manager.directives.conftest import A_CHANGE, A_SWITCH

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


@pytest.mark.parametrize(
    "fields",
    [
        b"\xff=1",
        *(without(name, A_SWITCH) for name in A_SWITCH),
        A_SWITCH | {"another": "1"},
        *(A_SWITCH | {ON: on} for on in ("", "On", "true", "1")),
        *(A_SWITCH | {HOUSE_RULE: rule} for rule in ("", "04", "-4", "4.0", "four")),
        *(A_SWITCH | {CHANGES: count} for count in ("", "-1", "01", "one", str(MOST_CHANGES))),
        A_CHANGE,
    ],
)
def test_rule_30_a_body_that_isnt_the_switchs_form_is_read_no_further(
    browser_of, caller, instance, fields
):
    assert browser_of(caller, warden=True).post(fields).status_code == 400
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
def test_rule_30_a_switchs_origin_session_and_type_are_checked_first(
    browser_of, caller, instance, headers, status
):
    assert browser_of(caller, warden=True).post(A_SWITCH, **headers).status_code == status
    assert instance.sent == []


def test_rule_30_a_switch_over_the_cap_is_a_413(browser_of, caller, instance):
    browser = browser_of(caller, warden=True)
    assert browser.post(b"reason=" + b"a" * 200_000).status_code == 413
    assert instance.sent == []


A_TIME = "2026-01-02T03:04:05+00:00"
RULES = [
    {HOUSE_RULE: 4, ON: False, CHANGES: 3, AT: A_TIME, REASON: "zz-why"},
    {HOUSE_RULE: 5, ON: True, CHANGES: 0, AT: None, REASON: None},
]
WARDENS_REPLY = {
    MEMBERS: [
        {
            MEMBER: "member-1",
            PARTS: without(HOUSE_RULES_OFF, REPLY[MEMBERS][0][PARTS]) | {HOUSE_RULES: RULES},
        }
    ]
}


def the_rules(reply):
    return reply[MEMBERS][0][PARTS][HOUSE_RULES]


def test_rule_30_the_wardens_reply_in_its_form_is_read():
    [member] = wardens_parts_of(WARDENS_REPLY)
    assert member.parts is not None
    four, five = member.parts.house_rules
    assert (four.on, four.changes, four.at, four.reason) == (False, 3, A_TIME, "zz-why")
    assert (five.on, five.changes, five.at, five.reason) == (True, 0, None, None)
    assert member.parts.house_rules_off == (4,)


@pytest.mark.parametrize(
    "change",
    [
        lambda reply: reply[MEMBERS][0][PARTS].pop(HOUSE_RULES),
        lambda reply: reply[MEMBERS][0][PARTS].update({HOUSE_RULES_OFF: [4]}),
        lambda reply: the_rules(reply).pop(),
        lambda reply: the_rules(reply).append(copy.deepcopy(the_rules(reply)[0])),
        lambda reply: the_rules(reply)[1].update({HOUSE_RULE: 4}),
        lambda reply: the_rules(reply)[1].update({HOUSE_RULE: 6}),
        lambda reply: the_rules(reply)[1].update({ON: False}),
        lambda reply: the_rules(reply)[1].update({ON: None}),
        lambda reply: the_rules(reply)[1].update({CHANGES: 1}),
        lambda reply: the_rules(reply)[1].update({REASON: "zz-why"}),
        lambda reply: the_rules(reply)[0].update({CHANGES: 0}),
        lambda reply: the_rules(reply)[0].update({REASON: None}),
        lambda reply: the_rules(reply)[0].update({AT: None}),
        lambda reply: the_rules(reply)[0].update({AT: "2026-01-02T03:04:05"}),
        lambda reply: the_rules(reply)[0].update({AT: "zz-yesterday"}),
        lambda reply: the_rules(reply)[0].pop(AT),
        lambda reply: the_rules(reply)[0].update(another=1),
    ],
)
def test_rule_30_a_wardens_reply_that_isnt_in_its_form_is_refused(change):
    reply = copy.deepcopy(WARDENS_REPLY)
    change(reply)
    with pytest.raises(NotItsForm) as refused:
        wardens_parts_of(reply)
    assert "zz-" not in str(refused.value)
