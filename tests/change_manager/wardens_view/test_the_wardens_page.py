"""The Warden's pages: the list of this client's works, `/warden`, and each work with its record,
from the instance's Warden's reads (HQ decisions D-128 and D-129). For work the Warden may do
nothing to, a page has no form but sign-out; `tests/change_manager/acts/` holds the rest. Signed
out, it links to the Warden's sign-in and reads nothing. A login the instance refuses ends the
Warden's session; a read that couldn't check is a 503 that lists no work."""

import pytest

from sds.change_manager.page_text import WORK_COULDNT_BE_READ
from sds.change_manager.pages import PAGE_HEADERS
from sds.change_manager.sign_in_parts import SIGN_OUT_PATH, WARDENS_PATH, WARDENS_SIGN_IN_PATH
from sds.change_manager.sign_in_routes import WARDENS_SESSION_COOKIE
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from sds.record.read_the_record import Unreadable
from tests.change_manager.conftest import INSTANCE_URL, WORK
from tests.change_manager.test_pages import Page
from tests.change_manager.wardens_view.conftest import as_the_warden, got

MARKED = "made-up <b>\"marked\" & 'quoted'</b>"


def buttons(text):
    return text.count("<button")


@pytest.mark.parametrize("path", ["", f"/works/{WORK}", "/onboarding/member-1"])
def test_signed_out_a_wardens_page_links_to_the_wardens_sign_in_and_reads_nothing(
    change_manager, instance, path
):
    response = got(change_manager, f"{WARDENS_PATH}{path}")
    assert response.status_code == 200
    page = Page(response.text)
    back = f"?back={WARDENS_PATH}{path}" if path else ""
    assert page.links == [f"{WARDENS_SIGN_IN_PATH}{back}"]
    assert page.forms == []
    assert instance.sent == []


def test_the_wardens_page_reads_the_wardens_read_with_the_wardens_token(
    change_manager, instance, read_body, wardens_session, wardens_token
):
    instance.replies(200, read_body)
    assert got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session)).status_code == 200
    [(method, url, headers, _body)] = instance.sent
    assert (method, url) == ("GET", f"{INSTANCE_URL}{wire.WARDENS_RECORD}?{wire.PAGE}=1")
    assert headers["Authorization"] == f"Bearer {wardens_token.reveal()}"


def test_the_wardens_pages_show_each_work_and_its_record_and_no_form_where_no_act_has_an_effect(
    change_manager, instance, read_body, wardens_session
):
    work = read_body[wire.WORKS][0]
    work[wire.ENTRIES] = [{"kind": "requested", "text": MARKED}]
    other = {**work, wire.WORK: "work-made-up-2", wire.ENTRIES: []}
    read_body[wire.WORKS].append(other)
    instance.replies(200, read_body)
    home = got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session))
    listed = Page(home.text)
    assert "work-made-up-2" in listed.text
    assert [form["action"] for form in listed.forms] == [SIGN_OUT_PATH]
    link = f"{WARDENS_PATH}/works/{WORK}"
    assert link in listed.links
    response = got(change_manager, link, **as_the_warden(wardens_session))
    assert response.status_code == 200
    page = Page(response.text)
    assert WORK in page.text
    assert work[wire.VERSIONS][0][wire.FINGERPRINT] in page.text
    assert MARKED in page.text
    assert MARKED not in response.text
    assert [form["action"] for form in page.forms] == [SIGN_OUT_PATH]
    assert buttons(response.text) == 1
    assert page.links == [WARDENS_PATH]
    headers = {name.lower(): value for name, value in response.headers.items()}
    assert {name.lower(): value for name, value in PAGE_HEADERS.items()}.items() <= headers.items()


def test_the_wardens_page_names_each_work_that_couldnt_be_read(
    change_manager, instance, read_body, wardens_session
):
    read_body[wire.UNREAD] = [{wire.WORK: "work-made-up-unread", wire.WHY: Unreadable.ENTRIES.name}]
    instance.replies(200, read_body)
    response = got(change_manager, WARDENS_PATH, **as_the_warden(wardens_session))
    assert "work-made-up-unread" in Page(response.text).text


EACH_PAGE = pytest.mark.parametrize(
    "path",
    [WARDENS_PATH, f"{WARDENS_PATH}/works/{WORK}", f"{WARDENS_PATH}/onboarding/member-1"],
    ids=["list", "work", "onboarding"],
)


@EACH_PAGE
def test_a_login_the_instance_refuses_ends_the_wardens_session(
    change_manager, instance, wardens_session, wardens_sessions, path
):
    instance.replies(
        400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}
    )
    response = got(change_manager, path, **as_the_warden(wardens_session))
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
@EACH_PAGE
def test_a_read_that_couldnt_check_is_a_503_that_lists_no_work(
    change_manager, instance, wardens_session, reply, path
):
    instance.replies(*reply)
    response = got(change_manager, path, **as_the_warden(wardens_session))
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


@pytest.mark.parametrize(
    "path",
    ["works/work-made-up-never", "works/", "works/%2E%2E", "onboarding/member-never", "nothing"],
)
def test_a_name_the_client_has_nothing_by_is_a_404(
    change_manager, instance, read_body, wardens_session, path
):
    instance.replies(200, read_body)
    response = got(change_manager, f"{WARDENS_PATH}/{path}", **as_the_warden(wardens_session))
    assert response.status_code == 404


def test_a_works_page_that_couldnt_be_read_says_so(
    change_manager, instance, read_body, wardens_session
):
    read_body[wire.UNREAD] = [{wire.WORK: "work-made-up-unread", wire.WHY: Unreadable.ENTRIES.name}]
    instance.replies(200, read_body)
    path = f"{WARDENS_PATH}/works/work-made-up-unread"
    response = got(change_manager, path, **as_the_warden(wardens_session))
    assert response.status_code == 503
    assert WORK_COULDNT_BE_READ in Page(response.text).text
