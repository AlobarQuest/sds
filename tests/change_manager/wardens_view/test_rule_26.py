"""Rule 26, the Warden's view's part: each part has only the access its job needs. A client's
session never reaches the Warden's page, and the Warden's session never reaches the client's works
or answer forms: each is held by its own sessions, under its own cookie, and a page reads only its
own. Neither reads or sends anything to the instance."""

import pytest

from sds.change_manager.sign_in_parts import HOME_PATH, SIGN_IN_PATH, WARDENS_PATH
from tests.change_manager.conftest import CHANGE_MANAGER_BASE, WORK
from tests.change_manager.test_pages import Page
from tests.change_manager.wardens_view.conftest import as_the_client, as_the_warden, got

FROM_ITS_PAGES = {"Origin": CHANGE_MANAGER_BASE}
FORM = {"Content-Type": "application/x-www-form-urlencoded"}


@pytest.mark.parametrize("cookie_of", [as_the_client, as_the_warden], ids=["client", "warden"])
@pytest.mark.parametrize("path", ["", f"/works/{WORK}", "/onboarding/member-1"])
def test_rule_26_a_clients_session_never_reaches_the_wardens_pages(
    change_manager, instance, read_body, clients_session, cookie_of, path
):
    instance.replies(200, read_body)
    response = got(change_manager, f"{WARDENS_PATH}{path}", **cookie_of(clients_session))
    assert response.status_code == 200
    # The page's one link holds the address that was asked for, and nothing says what's there.
    page = Page(response.text)
    assert WORK not in page.text
    assert len(page.links) == 1 and page.forms == []
    assert instance.sent == []


@pytest.mark.parametrize("cookie_of", [as_the_client, as_the_warden], ids=["client", "warden"])
@pytest.mark.parametrize("act", ["close", "retry", "lift"])
def test_rule_26_a_clients_session_never_reaches_the_wardens_acts(
    change_manager, instance, read_body, clients_session, cookie_of, act
):
    instance.replies(200, read_body)
    change_manager.cookies.clear()
    pairs = "; ".join(f"{name}={value}" for name, value in cookie_of(clients_session).items())
    response = change_manager.post(
        f"{WARDENS_PATH}/works/{WORK}/seen/0/{act}",
        content="confirm=yes",
        headers={**FROM_ITS_PAGES, **FORM, "Cookie": pairs},
    )
    assert response.status_code == 401
    assert instance.sent == []


@pytest.mark.parametrize("cookie_of", [as_the_client, as_the_warden], ids=["client", "warden"])
def test_rule_26_the_wardens_session_never_reaches_the_clients_works(
    change_manager, instance, read_body, wardens_session, cookie_of
):
    instance.replies(200, read_body)
    home = got(change_manager, HOME_PATH, **cookie_of(wardens_session))
    assert Page(home.text).links == [SIGN_IN_PATH]
    assert got(change_manager, f"/works/{WORK}", **cookie_of(wardens_session)).status_code == 401
    assert instance.sent == []


@pytest.mark.parametrize("cookie_of", [as_the_client, as_the_warden], ids=["client", "warden"])
@pytest.mark.parametrize(
    ("path", "form"),
    [
        (f"/works/{WORK}/versions/1/answer", "fingerprint=sha256%3A00&choice=approve"),
        (f"/works/{WORK}/rounds/1/acceptance", "acceptance=accept"),
        (f"/works/{WORK}/cancel", "confirm=yes"),
    ],
    ids=["answer", "acceptance", "cancel"],
)
def test_rule_26_the_wardens_session_never_reaches_the_clients_answer_forms(
    change_manager, instance, read_body, wardens_session, cookie_of, path, form
):
    instance.replies(200, read_body)
    change_manager.cookies.clear()
    pairs = "; ".join(f"{name}={value}" for name, value in cookie_of(wardens_session).items())
    response = change_manager.post(
        path, content=form, headers={**FROM_ITS_PAGES, **FORM, "Cookie": pairs}
    )
    assert response.status_code == 401
    assert instance.sent == []
