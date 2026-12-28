"""The Warden's switch of a house rule on the page of directives and version limits: what the page
says, what each refusal says, and that a switch whose answer couldn't be read is never said to be
recorded or not."""

import json

import pytest

from sds.change_manager import house_rule_text as text
from sds.change_manager.house_rule_pages import IS_OFF, IS_ON, WARDENS_DIRECTIVES_PATH
from sds.change_manager.page_text import NOTHING_RECORDED, WARDENS_LOGIN_ENDED
from sds.identity_and_secrets.outbound import NoAnswer, Reply
from sds.instance.web import wire
from sds.instance.web.wire import CHANGES, HOUSE_RULE, MEMBER, MOST_REASON_BYTES, ON, REASON
from sds.intake.answers import Refusal, Taken
from tests.change_manager.directives.conftest import A_SWITCH, recorded
from tests.change_manager.test_pages import Page
from tests.members_and_directives.changes_in_force.conftest import THE_NAME, switch

WHY = "zz-why-it-is-off"


def said(response):
    return Page(response.text).text


def test_the_page_says_what_each_switch_does_and_that_a_setting_can_keep_a_rule_off(
    wardens_browser, member_record
):
    page = wardens_browser.page().text
    assert "no longer restarts this member's app. It still reports it down" in page
    assert "makes no nightly backup" in page
    assert "A setting of the client's instance can also keep either rule off" in page
    assert "this switch doesn't change it" in page
    for rule in (4, 5):
        assert f"{text.RULE_TEXT[rule]}: On. Times changed: 0." in page
        assert text.SWITCH_ON_SAYS[rule] not in page
        member_record.add(switch(rule, 1, on=False))
    page = wardens_browser.page().text
    for rule in (4, 5):
        assert text.SWITCH_ON_SAYS[rule] in page
        assert text.SWITCH_OFF_SAYS[rule] not in page


def test_only_the_warden_is_shown_the_last_switchs_time_and_reason(
    browser, wardens_browser, member_record
):
    typed = {HOUSE_RULE: "4", REASON: f" <b>{WHY}</b>\t"}
    assert recorded(wardens_browser.post(wardens_browser.fields(**typed)), WARDENS_DIRECTIVES_PATH)
    [entry] = member_record.switches()
    assert (entry.on, entry.reason) == (False, f"<b>{WHY}</b>")

    shown = wardens_browser.get()
    last = f"{text.LAST_SWITCHED} {entry.at.isoformat()}. {text.BECAUSE} <b>{WHY}</b>"
    assert f"{text.RULE_TEXT[4]}: Off. Times changed: 1. {last}" in said(shown)
    assert "<b>" not in shown.text

    clients = browser.get()
    assert "switched off" in said(clients)
    assert WHY not in clients.text


def test_a_switch_sent_twice_is_recorded_once(wardens_browser, member_record):
    for _ in range(2):
        assert recorded(wardens_browser.post(A_SWITCH), WARDENS_DIRECTIVES_PATH)
    assert len(member_record.switches()) == 1


@pytest.mark.parametrize(
    ("changed", "refusal"),
    [
        ({CHANGES: "3"}, Refusal.CHANGED_SINCE),
        ({ON: IS_ON}, Refusal.ALREADY_SWITCHED),
        ({MEMBER: "zz-another"}, Refusal.NOT_A_MEMBER),
        ({HOUSE_RULE: "6"}, Refusal.NOT_AN_ANSWER),
        ({REASON: "  "}, Refusal.NOT_AN_ANSWER),
        ({REASON: "zz" * MOST_REASON_BYTES}, Refusal.CANT_BE_KEPT),
    ],
)
def test_each_refusal_has_its_own_text_and_records_nothing(
    wardens_browser, member_record, changed, refusal
):
    kept = list(member_record.kept)
    response = wardens_browser.post(A_SWITCH | changed)
    assert response.status_code == 409
    assert text.REFUSED[refusal] in said(response)
    assert "nothing was recorded" in said(response)
    assert WARDENS_DIRECTIVES_PATH in Page(response.text).links
    assert (A_SWITCH | changed)[REASON].strip() in response.text
    assert member_record.kept == kept


@pytest.mark.parametrize(
    "reply",
    [
        NoAnswer("made up"),
        Reply(503, json.dumps({wire.TAKEN: Taken.COULDNT_CHECK.value}).encode()),
        # The instance one release behind has no such path.
        Reply(404, b'{"detail": "Not Found"}'),
        Reply(200, b"not json"),
    ],
    ids=["unreachable", "couldn't check", "a release behind", "not its form"],
)
def test_a_switch_that_couldnt_check_says_it_cant_tell_and_is_sent_once(
    browser_of, caller, instance, reply
):
    if isinstance(reply, Exception):
        instance.raises = reply
    else:
        instance.reply = reply
    response = browser_of(caller, warden=True).post(A_SWITCH)
    assert response.status_code == 503
    assert text.CANT_TELL in said(response)
    assert "nothing was recorded" not in said(response).lower()
    [(method, _url, _headers, body)] = instance.sent
    assert method == "POST"
    assert json.loads(body) == {
        MEMBER: THE_NAME.name,
        HOUSE_RULE: 4,
        ON: False,
        REASON: A_SWITCH[REASON],
        CHANGES: 0,
    }


def test_a_login_the_instance_refuses_ends_the_session_and_says_nothing_was_recorded(
    browser_of, caller, instance
):
    instance.replies(
        400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}
    )
    browser = browser_of(caller, warden=True)
    response = browser.post(A_SWITCH)
    assert response.status_code == 403
    assert f"{WARDENS_LOGIN_ENDED} {NOTHING_RECORDED}" in said(response)
    again = browser.post(A_SWITCH)
    assert again.status_code == 401
    assert NOTHING_RECORDED in said(again)


def test_the_form_switches_to_the_state_the_rule_isnt_in(wardens_browser, member_record):
    for number, to in enumerate((IS_OFF, IS_ON, IS_OFF), start=1):
        fields = wardens_browser.fields(**{HOUSE_RULE: "5", REASON: f"reason {number}"})
        assert (fields[ON], fields[CHANGES]) == (to, str(number - 1))
        assert recorded(wardens_browser.post(fields), WARDENS_DIRECTIVES_PATH)
    assert [each.on for each in member_record.switches()] == [False, True, False]
