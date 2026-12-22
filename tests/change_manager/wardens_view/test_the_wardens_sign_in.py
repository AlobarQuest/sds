"""The Warden's sign-in: the same PKCE sign-in as the client's, at the same login service, as the
Warden's view. It starts at `/warden/sign-in`, comes back at `/warden/signed-in`, and begins a
Warden's session, kept apart from the client's, that lands on the Warden's page. Change Manager
stays a public client: the exchange sends a verifier, and no client secret."""

from urllib.parse import parse_qs, urlsplit

from sds.change_manager.sign_in_parts import WARDENS_PATH, WARDENS_SIGN_IN_PATH
from sds.change_manager.sign_in_routes import (
    SESSION_COOKIE,
    STATE_COOKIE,
    WARDENS_SESSION_COOKIE,
    WARDENS_STATE_COOKIE,
)
from tests.change_manager.conftest import AUTHORIZATION_ADDRESS, CHANGE_MANAGER_BASE
from tests.identity_and_secrets.wardens_login.conftest import WARDENS_AUDIENCE

WARDENS_CALLBACK = f"{CHANGE_MANAGER_BASE}/warden/signed-in"


def test_the_start_sends_the_browser_to_the_login_service_as_the_wardens_view(
    change_manager, pending, wardens_pending
):
    response = change_manager.get(WARDENS_SIGN_IN_PATH)
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith(f"{AUTHORIZATION_ADDRESS}?")
    query = parse_qs(urlsplit(location).query)
    assert query["client_id"] == [WARDENS_AUDIENCE]
    assert query["redirect_uri"] == [WARDENS_CALLBACK]
    assert query["code_challenge_method"] == ["S256"]
    assert WARDENS_STATE_COOKIE in response.cookies
    assert STATE_COOKIE not in response.cookies
    sealed = response.cookies[WARDENS_STATE_COOKIE]
    assert wardens_pending.opened(sealed).state == query["state"][0]
    assert pending.opened(sealed) is None


def test_the_callback_begins_a_wardens_session_and_lands_on_the_wardens_page(
    wardens_sign_in, sessions, wardens_sessions, made_up_login_service
):
    response = wardens_sign_in()
    assert response.status_code == 303
    assert response.headers["location"] == WARDENS_PATH
    assert WARDENS_SESSION_COOKIE in response.cookies
    assert SESSION_COOKIE not in response.cookies
    assert (len(sessions), len(wardens_sessions)) == (0, 1)
    [(_method, _url, _headers, form)] = made_up_login_service.posts()
    sent = parse_qs(form.decode())
    assert sent["client_id"] == [WARDENS_AUDIENCE]
    assert sent["redirect_uri"] == [WARDENS_CALLBACK]
    assert sent["code_verifier"][0]
    assert "client_secret" not in sent


def test_a_clients_sign_in_isnt_finished_at_the_wardens_callback(
    change_manager, made_up_login_service, wardens_sessions
):
    start = change_manager.get("/sign-in")
    [state] = parse_qs(urlsplit(start.headers["location"]).query)["state"]
    change_manager.cookies.clear()
    response = change_manager.get(
        "/warden/signed-in",
        params={"state": state, "code": "made-up-code-1"},
        headers={"Cookie": f"{WARDENS_STATE_COOKIE}={start.cookies[STATE_COOKIE]}"},
    )
    assert response.status_code == 403
    assert made_up_login_service.posts() == []
    assert len(wardens_sessions) == 0
