"""The client's page of directives and version limits, and the Warden's: what each says, what each
refusal says, and that nothing couldn't-check is ever shown as nothing set. A change that isn't
recorded adds no entry."""

import json
from dataclasses import replace

import pytest

from sds.change_manager import directive_text as text
from sds.change_manager.caller import Caller
from sds.change_manager.house_rule_pages import SWITCH_PATH, WARDENS_DIRECTIVES_PATH
from sds.change_manager.house_rule_text import RULE_TEXT
from sds.change_manager.page_text import LOGIN_ENDED, NOT_A_FORM, NOTHING_RECORDED
from sds.change_manager.sign_in_parts import DIRECTIVES_PATH, HOME_PATH, SIGN_OUT_PATH, WARDENS_PATH
from sds.identity_and_secrets.outbound import NoAnswer, Reply
from sds.instance.web import wire
from sds.instance.web.wire import ANSWER, BELOW, CHANGES, DIRECTIVE, MEMBER, SET, VERSION_LIMIT
from sds.intake.answers import Refusal, Taken
from sds.members_and_directives.house_rules import CAN_BE_TURNED_OFF
from sds.members_and_directives.kinds_of_change import TO_A_NEW_MAJOR_VERSION
from sds.record.member_entries import MemberName
from tests.change_manager.conftest import INSTANCE, to_the_instance
from tests.change_manager.directives.conftest import A_CHANGE, KIND, recorded
from tests.change_manager.test_pages import Page, assert_page_headers
from tests.members_and_directives.changes_in_force.conftest import (
    THE_NAME,
    directive,
    onboard,
    switch,
)

DEPENDENCY = "dep-zq31"
A_LIMIT = {
    MEMBER: THE_NAME.name,
    VERSION_LIMIT: DEPENDENCY,
    ANSWER: SET,
    BELOW: "8.0.0",
    CHANGES: "0",
}
COULDNT_CHECK = {wire.TAKEN: Taken.COULDNT_CHECK.value}


NEVER_SWITCHED = [
    {wire.HOUSE_RULE: rule, wire.ON: True, CHANGES: 0, wire.AT: None, wire.REASON: None}
    for rule in CAN_BE_TURNED_OFF
]


def in_force(*, warden=False, **others):
    """A made-up instance's reply to the client's read of what's in force, or the Warden's, for one
    member."""
    parts = {
        wire.DIRECTIVES: [{DIRECTIVE: KIND, wire.ON: False, CHANGES: 0, wire.ON_OFFER: True}],
        wire.VERSION_LIMITS: [],
    }
    parts |= {wire.HOUSE_RULES: NEVER_SWITCHED} if warden else {wire.HOUSE_RULES_OFF: []}
    return {wire.MEMBERS: [{MEMBER: THE_NAME.name, wire.PARTS: parts | others}]}


def said(response):
    return Page(response.text).text


def test_the_page_says_what_each_one_does(browser):
    page = browser.page()
    for each in (
        text.WHAT_A_DIRECTIVE_APPROVES,
        text.WHAT_TURNING_OFF_LEAVES,
        text.WHAT_A_LIMIT_STOPS,
    ):
        assert each in page.text
    assert "approves a kind of change in advance" in page.text
    assert "doesn't undo what's already approved" in page.text
    assert "A security patch still applies, even past a version limit" in page.text
    assert_page_headers(browser.get())


def test_each_home_page_links_to_its_own(browser_of, caller, instance, read_body):
    instance.replies(200, read_body)
    for warden, home, link in (
        (False, HOME_PATH, DIRECTIVES_PATH),
        (True, WARDENS_PATH, WARDENS_DIRECTIVES_PATH),
    ):
        response = browser_of(caller, warden=warden).get(home)
        assert link in Page(response.text).links


def test_the_wardens_page_shows_the_same_facts_with_no_form_for_a_directive_or_a_limit(
    browser, wardens_browser, member_record
):
    assert recorded(browser.post(A_CHANGE))
    assert recorded(browser.post(A_LIMIT))
    member_record.add(switch(4, 1, on=False))

    clients, wardens = browser.page(), wardens_browser.page()

    for fact in (
        f"{text.DIRECTIVE_TEXT[KIND]}: On. Times changed: 1.",
        f"{DEPENDENCY} stays below 8.0.0. Times changed: 1.",
    ):
        assert fact in clients.text
        assert fact in wardens.text
    assert text.HOUSE_RULE_OFF_TEXT[4] in clients.text
    assert text.OFF_BY_A_SETTING in clients.text
    assert text.HOUSE_RULE_OFF_TEXT[5] not in clients.text
    assert {form["action"] for form in wardens.forms} == {SIGN_OUT_PATH, SWITCH_PATH}


def test_one_thats_no_longer_on_offer_can_be_turned_off_and_not_on_again(browser, member_record):
    kind = TO_A_NEW_MAJOR_VERSION.name
    member_record.add(replace(directive(1, on=True), kind=kind))
    assert text.NOT_ON_OFFER in browser.page().text
    assert recorded(browser.post(browser.fields(**{DIRECTIVE: kind, ANSWER: wire.REMOVE})))
    page = browser.page()
    assert f"{text.DIRECTIVE_TEXT[kind]}: Off." in page.text
    names = [each.get("value") for form in page.answer_forms() for each in form["inputs"]]
    assert kind not in names


def test_what_the_client_types_loses_the_spaces_around_it(browser, member_record):
    typed = {VERSION_LIMIT: f" {DEPENDENCY} ", BELOW: " 8.0.0\t"}
    assert recorded(browser.post(browser.fields(**typed)))
    [change] = member_record.changes()
    assert (change.dependency, change.below) == (DEPENDENCY, "8.0.0")


def test_a_change_from_an_old_page_is_refused_and_says_to_look_again(browser, member_record):
    old = browser.fields(**{VERSION_LIMIT: DEPENDENCY, BELOW: "7.0.0"})
    assert recorded(browser.post(A_LIMIT))
    response = browser.post(old)
    assert response.status_code == 409
    assert "Look at the page again" in said(response)
    assert DIRECTIVES_PATH in Page(response.text).links
    assert len(member_record.changes()) == 1


def test_a_limit_set_as_new_for_a_dependency_that_has_one_says_its_on_the_page(
    browser, member_record
):
    assert recorded(browser.post(A_LIMIT))
    typed = {VERSION_LIMIT: DEPENDENCY, BELOW: "9.0.0"}
    response = browser.post(browser.fields(**typed, **{CHANGES: "0"}))
    assert (response.status_code, text.ALREADY_LISTED in said(response)) == (409, True)
    assert len(member_record.changes()) == 1


def test_a_change_from_a_page_shown_before_a_directive_changed_twice_is_refused(
    browser, member_record
):
    old = browser.fields(**{DIRECTIVE: KIND})
    assert recorded(browser.post(old))
    assert recorded(browser.post(browser.fields(**{DIRECTIVE: KIND, ANSWER: wire.REMOVE})))
    response = browser.post(old)
    assert (response.status_code, text.REFUSED[Refusal.CHANGED_SINCE] in said(response)) == (
        409,
        True,
    )
    assert len(member_record.changes()) == 2


def test_a_change_sent_twice_is_recorded_once(browser, member_record):
    for _ in range(2):
        assert recorded(browser.post(A_CHANGE))
        assert recorded(browser.post(A_LIMIT))
    assert len(member_record.changes()) == 2


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        (A_CHANGE | {DIRECTIVE: TO_A_NEW_MAJOR_VERSION.name}, Refusal.NOT_ON_OFFER),
        (A_CHANGE | {DIRECTIVE: "zz-no-such-kind"}, Refusal.NOT_ON_OFFER),
        (A_LIMIT | {VERSION_LIMIT: "Not A Name"}, Refusal.NOT_A_DEPENDENCY),
        (A_LIMIT | {VERSION_LIMIT: " "}, Refusal.NOT_A_DEPENDENCY),
        (A_LIMIT | {BELOW: "8.0"}, Refusal.NOT_A_RELEASE_VERSION),
        (A_LIMIT | {BELOW: "8.0.0-rc.1"}, Refusal.NOT_A_RELEASE_VERSION),
        (A_LIMIT | {CHANGES: "3"}, Refusal.CHANGED_SINCE),
    ],
)
def test_each_refusal_has_its_own_text_and_records_nothing(browser, member_record, change, refusal):
    response = browser.post(change)
    assert response.status_code == 409
    assert text.REFUSED[refusal] in said(response)
    assert "nothing was recorded" in said(response)
    assert "zz-no-such-kind" not in response.text
    assert member_record.changes() == []


def test_a_member_that_isnt_the_clients_is_a_404_and_nothing_is_sent(browser, member_record):
    response = browser.post(A_CHANGE | {MEMBER: "zz-another"})
    assert (response.status_code, text.NO_SUCH_MEMBER in said(response)) == (404, True)
    assert "zz-another" not in response.text
    assert member_record.changes() == []


@pytest.mark.parametrize("warden", [False, True], ids=["client", "Warden"])
def test_a_member_that_couldnt_be_read_says_so_beside_the_others(
    browser_of, real_caller, member_record, warden
):
    other = MemberName(client=THE_NAME.client, name="member-zq")
    onboard(member_record, other)
    member_record.unread = {THE_NAME}
    page = browser_of(real_caller, warden=warden).page()
    unread, read = page.text.split(other.name)
    assert text.MEMBER_UNREAD in unread
    rules_on = f"{RULE_TEXT[5]}: On" if warden else text.NO_HOUSE_RULE_OFF
    for nothing_set in ("Off", text.NO_LIMITS, rules_on):
        assert nothing_set not in unread
        assert nothing_set in read


def test_a_change_to_a_member_that_couldnt_be_read_isnt_sent(browser, member_record):
    member_record.unread = {THE_NAME}
    response = browser.post(A_CHANGE)
    assert response.status_code == 503
    assert text.CANT_TELL in said(response)
    assert "wasn't recorded" not in said(response)
    assert member_record.changes() == []


NO_REPLIES = pytest.mark.parametrize(
    "reply",
    [
        NoAnswer("made up"),
        Reply(503, json.dumps(COULDNT_CHECK).encode()),
        # The instance one release behind has no such read.
        Reply(404, b'{"detail": "Not Found"}'),
        # The instance one release ahead gives another form.
        Reply(200, json.dumps(in_force(a_newer_key=[])).encode()),
    ],
    ids=["unreachable", "couldn't check", "a release behind", "a release ahead"],
)


@NO_REPLIES
@pytest.mark.parametrize("warden", [False, True], ids=["client", "Warden"])
def test_a_read_that_couldnt_check_says_so_and_shows_nothing_as_unset(
    browser_of, caller, instance, reply, warden
):
    if isinstance(reply, Exception):
        instance.raises = reply
    else:
        instance.reply = reply
    response = browser_of(caller, warden=warden).get()
    assert response.status_code == 503
    assert text.COULDNT_READ in said(response)
    for nothing_set in (text.NO_MEMBERS, text.NO_LIMITS, THE_NAME.name):
        assert nothing_set not in said(response)


@NO_REPLIES
def test_a_change_isnt_sent_when_whats_in_force_couldnt_be_checked(
    browser_of, caller, instance, reply
):
    if isinstance(reply, Exception):
        instance.raises = reply
    else:
        instance.reply = reply
    response = browser_of(caller).post(A_CHANGE)
    assert response.status_code == 503
    assert text.CANT_TELL in said(response)
    assert "wasn't recorded" not in said(response)
    assert [method for method, *_ in instance.sent if method == "POST"] == []


class ReadsThen:
    """The made-up instance, giving what's in force to a read and `reply` to a change."""

    def __init__(self, instance, reply):
        self.instance, self.reply = instance, reply

    def __call__(self, method, *request, **options):
        self.instance.reply = Reply(200, json.dumps(in_force()).encode())
        given = self.instance(method, *request, **options)
        return self.reply if method == "POST" else given


@pytest.fixture
def replies_to_a_change(browser_of, placed, instance):
    """The client's browser, at an instance that gives a change the reply."""

    def of(status, body):
        sender = ReadsThen(instance, Reply(status, json.dumps(body).encode()))
        return browser_of(Caller(INSTANCE, to_the_instance(sender), placed))

    return of


def test_a_change_that_was_sent_and_couldnt_check_never_says_it_wasnt_recorded(
    replies_to_a_change, instance
):
    response = replies_to_a_change(503, COULDNT_CHECK).post(A_CHANGE)
    assert response.status_code == 503
    assert text.CANT_TELL in said(response)
    assert "wasn't recorded" not in said(response)
    [body] = [body for method, _url, _headers, body in instance.sent if method == "POST"]
    assert json.loads(body) == {
        MEMBER: THE_NAME.name,
        DIRECTIVE: KIND,
        ANSWER: SET,
        CHANGES: 0,
    }


@pytest.mark.parametrize("sends", [False, True], ids=["page", "change"])
def test_a_login_the_instance_refuses_ends_the_session(browser_of, caller, instance, sends):
    instance.replies(
        400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}
    )
    browser = browser_of(caller)
    response = browser.post(A_CHANGE) if sends else browser.get()
    assert (response.status_code, LOGIN_ENDED in said(response)) == (403, True)
    assert (NOTHING_RECORDED in said(response)) is sends
    assert browser.get().status_code == 401


def test_every_value_is_escaped(browser_of, caller, instance):
    marked = "<b>\"zz\" & 'zz'</b>"
    switched = {wire.ON: False, CHANGES: 1, wire.AT: "2026-01-02T03:04:05+00:00"}
    for warden, rules, times in (
        (False, {wire.HOUSE_RULES_OFF: [9]}, 4),
        (
            True,
            {
                wire.HOUSE_RULES: [
                    {wire.HOUSE_RULE: rule, wire.REASON: marked} | switched
                    for rule in CAN_BE_TURNED_OFF
                ]
            },
            6,
        ),
    ):
        body = in_force(
            warden=warden,
            directives=[{DIRECTIVE: marked, wire.ON: True, CHANGES: 1, wire.ON_OFFER: False}],
            version_limits=[{VERSION_LIMIT: marked, BELOW: marked, CHANGES: 1}],
            **rules,
        )
        body[wire.MEMBERS][0][MEMBER] = marked
        instance.replies(200, body)
        response = browser_of(caller, warden=warden).get()
        assert response.status_code == 200
        assert "<b>" not in response.text
        assert said(response).count(marked) == times
        assert (f"{text.HOUSE_RULE_OFF} 9." in said(response)) is not warden


def test_a_client_with_no_onboarded_member_is_told_so(browser_of, caller, instance):
    instance.replies(200, {wire.MEMBERS: []})
    assert text.NO_MEMBERS in browser_of(caller).page().text


def test_an_answer_that_isnt_a_changes_form_says_so(browser):
    response = browser.post({"confirm": "yes"})
    assert (response.status_code, NOT_A_FORM in said(response)) == (400, True)


def test_the_directive_for_updates_within_a_major_version_says_it_covers_those_below_one():
    said = text.DIRECTIVE_TEXT[KIND]
    assert "below 1.0, such as from 0.2 to 0.3, which may change how it behaves" in said
