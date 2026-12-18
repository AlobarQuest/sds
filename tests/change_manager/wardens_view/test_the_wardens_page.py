"""The Warden's page, `/warden`: every work of this client, each with its record, from the
instance's Warden's read, for viewing only (HQ decisions D-128 and D-129). It has no form but
sign-out, and no button that answers, approves, accepts, closes, retries, or lifts. Signed out, it
links to the Warden's sign-in and reads nothing. A login the instance refuses ends the Warden's
session; a read that couldn't check is a 503 that lists no work."""

import pytest

from sds.change_manager.pages import PAGE_HEADERS
from sds.change_manager.sign_in_parts import SIGN_OUT_PATH, WARDENS_PATH, WARDENS_SIGN_IN_PATH
from sds.change_manager.sign_in_routes import WARDENS_SESSION_COOKIE
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from sds.record.read_the_record import Unreadable
from tests.change_manager.conftest import INSTANCE, WORK
from tests.change_manager.test_pages import Page
from tests.change_manager.wardens_view.conftest import as_the_warden, got

MARKED = "made-up <b>\"marked\" & 'quoted'</b>"


def buttons(text):
    return text.count("<button")


def test_signed_out_the_wardens_page_links_to_the_wardens_sign_in_and_reads_nothing(
    change_manager, instance
):
    response = got(change_manager, WARDENS_PATH)
    assert response.status_code == 200
    page = Page(response.text)
    assert page.links == [WARDENS_SIGN_IN_PATH]
    assert page.forms == []
    assert instance.sent == []


def test_the_wardens_page_reads_the_wardens_read_with_the_wardens_token(
    change_manager, instance, read_body, wardens_session, wardens_token
):
    instance.replies(200, read_body)
    assert got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session)).status_code == 200
    [(method, url, headers, _body)] = instance.sent
    assert (method, url) == ("GET", f"https://{INSTANCE}{wire.WARDENS_RECORD}")
    assert headers["Authorization"] == f"Bearer {wardens_token.reveal()}"


def test_the_wardens_page_shows_each_work_with_its_record_and_no_form_but_sign_out(
    change_manager, instance, read_body, wardens_session
):
    work = read_body[wire.WORKS][0]
    work[wire.ENTRIES] = [{"kind": "requested", "text": MARKED}]
    other = {**work, wire.WORK: "work-made-up-2", wire.ENTRIES: []}
    read_body[wire.WORKS].append(other)
    instance.replies(200, read_body)
    response = got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session))
    assert response.status_code == 200
    page = Page(response.text)
    assert WORK in page.text and "work-made-up-2" in page.text
    assert work[wire.VERSIONS][0][wire.FINGERPRINT] in page.text
    assert MARKED in page.text
    assert MARKED not in response.text
    assert [form["action"] for form in page.forms] == [SIGN_OUT_PATH]
    assert buttons(response.text) == 1
    assert page.links == []
    headers = {name.lower(): value for name, value in response.headers.items()}
    assert {name.lower(): value for name, value in PAGE_HEADERS.items()}.items() <= headers.items()


def test_the_wardens_page_names_each_work_that_couldnt_be_read(
    change_manager, instance, read_body, wardens_session
):
    read_body[wire.UNREAD] = [{wire.WORK: "work-made-up-unread", wire.WHY: Unreadable.ENTRIES.name}]
    instance.replies(200, read_body)
    response = got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session))
    assert "work-made-up-unread" in Page(response.text).text


def test_a_login_the_instance_refuses_ends_the_wardens_session(
    change_manager, instance, wardens_session, wardens_sessions
):
    instance.replies(
        400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}
    )
    response = got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session))
    assert response.status_code == 403
    assert wardens_sessions.token_of(wardens_session) is None
    cleared = response.headers["set-cookie"]
    assert cleared.startswith(f'{WARDENS_SESSION_COOKIE}=""')
    assert "Max-Age=0" in cleared


@pytest.mark.parametrize(
    "reply",
    [(503, {wire.TAKEN: Taken.COULDNT_CHECK.value}), (200, {"not": "its form"})],
    ids=["couldn't check", "not its form"],
)
def test_a_read_that_couldnt_check_is_a_503_that_lists_no_work(
    change_manager, instance, wardens_session, reply
):
    instance.replies(*reply)
    response = got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session))
    assert response.status_code == 503
    assert WORK not in response.text
    assert Page(response.text).forms == [{"action": SIGN_OUT_PATH, "inputs": []}]


def test_a_record_whose_every_work_is_unread_doesnt_say_it_has_none(
    change_manager, instance, wardens_session
):
    unread = [{wire.WORK: "work-made-up-unread", wire.WHY: Unreadable.ENTRIES.name}]
    instance.replies(
        200, {wire.WORKS: [], wire.UNREAD: unread, wire.ONBOARDINGS: [], wire.EXPOSURES: []}
    )
    response = got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session))
    text = Page(response.text).text
    assert "work-made-up-unread" in text
    assert "no works" not in text
