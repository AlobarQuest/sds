"""Change Manager's sign-in routes, against the made-up login service: the start sends the browser
to the login service with a state cookie; the callback finishes the sign-in and begins a session,
or refuses, or couldn't check, and clears the state cookie whatever its answer; sign-out ends the
session. Cookies are judged on the raw `Set-Cookie` headers, since the test client's jar doesn't
enforce `SameSite`."""

import dataclasses
import secrets
import time
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, urlsplit

import pytest

from sds.change_manager.application import change_manager_application
from sds.change_manager.pending_sign_ins import MOST as MOST_WAITING
from sds.change_manager.pending_sign_ins import OLDEST_SECONDS
from sds.change_manager.sessions import MOST as MOST_SESSIONS
from sds.change_manager.sign_in_parts import (
    FIXED_PATHS,
    HOME_PATH,
    SIGN_IN_PATH,
    SIGN_OUT_PATH,
    WORKS_PATH,
    is_its_own,
)
from sds.change_manager.sign_in_routes import SESSION_COOKIE, STATE_COOKIE
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.request_ids import HEADER
from tests.change_manager.conftest import (
    AUTHORIZATION_ADDRESS,
    BUILD,
    CALLBACK_PATH,
    CHANGE_MANAGER_BASE,
    WrongShape,
    client_of,
)

LIFETIME = 600
NO_STORE = {"cache-control": "no-store", "referrer-policy": "no-referrer"}
# Change Manager's own origin, which a browser's sign-out form sends.
FROM_ITS_PAGES = {"Origin": CHANGE_MANAGER_BASE}


def set_cookies(response):
    """Each cookie the response sets or clears, by name: its value and its attributes."""
    found = {}
    for header in response.headers.get_list("set-cookie"):
        parsed = SimpleCookie()
        parsed.load(header)
        [(name, morsel)] = parsed.items()
        found[name] = (morsel.value, header)
    return found


def attributes_of(header):
    """A `Set-Cookie` header's attributes, in lowercase, with their values."""
    _pair, *attributes = (part.strip() for part in header.split(";"))
    return {name.lower(): value for name, _eq, value in (one.partition("=") for one in attributes)}


def sent_with(client, method, path, cookies=None, **options):
    """`method` on `path`, with exactly `cookies`, if any, and none the client kept."""
    client.cookies.clear()
    if cookies:
        pairs = "; ".join(f"{name}={value}" for name, value in cookies.items())
        options["headers"] = {**options.get("headers", {}), "Cookie": pairs}
    return client.request(method, path, **options)


@pytest.fixture
def expires_at():
    """The token's end, after the real time the check judges it by."""
    return int(time.time()) + LIFETIME


def started(change_manager):
    """A started sign-in: its state, and the start's address's nonce."""
    response = sent_with(change_manager, "GET", SIGN_IN_PATH)
    assert response.status_code == 303
    return set_cookies(response)[STATE_COOKIE][0], query_of_location(response)["nonce"][0]


def query_of_location(response):
    return parse_qs(urlsplit(response.headers["location"]).query)


def called_back(change_manager, state, params=None, cookies=None):
    """The callback, with `params` (the state and a code, unless given) and the state cookie."""
    params = {"state": state, "code": "made-up-code-1"} if params is None else params
    cookies = {STATE_COOKIE: state} if cookies is None else cookies
    return sent_with(change_manager, "GET", CALLBACK_PATH, cookies, params=params)


@pytest.fixture
def signed_in(change_manager, made_up_login_service, login_service, expires_at):
    """Sign in once, with `cookies` beside the state cookie; gives the callback's response and the
    token the login service gave."""

    def sign_in(**cookies):
        state, nonce = started(change_manager)
        token = login_service.token(login_service.claims(nonce=nonce, exp=expires_at))
        made_up_login_service.gives_token(token)
        response = called_back(change_manager, state, cookies={STATE_COOKIE: state, **cookies})
        return response, token

    return sign_in


def assert_the_state_cookie_is_cleared(response):
    value, header = set_cookies(response)[STATE_COOKIE]
    assert value == ""
    assert {"max-age": "0", "path": "/", "secure": ""}.items() <= attributes_of(header).items()


def assert_an_error(response, status, code):
    assert response.status_code == status
    assert response.json() == {
        "error": {
            "code": code,
            "message": response.json()["error"]["message"],
            "request_id": response.headers[HEADER],
        }
    }
    assert response.json()["error"]["message"].strip()


# The start.


def test_the_start_sends_the_browser_to_the_login_service_with_a_state_cookie(change_manager):
    response = sent_with(change_manager, "GET", SIGN_IN_PATH)
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith(f"{AUTHORIZATION_ADDRESS}?")
    [state] = query_of_location(response)["state"]
    assert set_cookies(response) == {STATE_COOKIE: (state, set_cookies(response)[STATE_COOKIE][1])}


def test_the_state_cookie_is_secure_http_only_lax_and_lasts_as_long_as_a_sign_in_waits(
    change_manager,
):
    _value, header = set_cookies(sent_with(change_manager, "GET", SIGN_IN_PATH))[STATE_COOKIE]
    assert STATE_COOKIE.startswith("__Host-")
    assert attributes_of(header) == {
        "httponly": "",
        "max-age": str(int(OLDEST_SECONDS)),
        "path": "/",
        "samesite": "lax",
        "secure": "",
    }


def test_the_start_at_the_most_waiting_couldnt_check(change_manager, pending):
    for _ in range(MOST_WAITING):
        pending.begin()
    response = sent_with(change_manager, "GET", SIGN_IN_PATH)
    assert_an_error(response, 503, "sign_in_couldnt_check")
    assert set_cookies(response) == {}


# The callback.


def test_a_whole_sign_in_begins_a_session_holding_the_token(signed_in, sessions, wall_clock):
    response, token = signed_in()
    assert response.status_code == 303
    assert response.headers["location"] == HOME_PATH
    session_id, header = set_cookies(response)[SESSION_COOKIE]
    assert sessions.token_of(session_id) == token
    assert SESSION_COOKIE.startswith("__Host-")
    assert attributes_of(header) == {
        "httponly": "",
        "max-age": str(sessions.seconds_left(session_id)),
        "path": "/",
        "samesite": "lax",
        "secure": "",
    }
    assert_the_state_cookie_is_cleared(response)


def test_the_session_cookie_lasts_until_the_session_ends(signed_in, sessions, wall_clock):
    wall_clock.now = time.time() + LIFETIME - 300
    response, _token = signed_in()
    session_id, header = set_cookies(response)[SESSION_COOKIE]
    assert attributes_of(header)["max-age"] == str(sessions.seconds_left(session_id))
    assert 0 < sessions.seconds_left(session_id) <= 300


def test_each_sign_in_is_a_new_session_and_ends_the_one_its_cookie_named(signed_in, sessions):
    first, _token = signed_in()
    first_id = set_cookies(first)[SESSION_COOKIE][0]
    second, token = signed_in(**{SESSION_COOKIE: first_id})
    second_id = set_cookies(second)[SESSION_COOKIE][0]
    assert second_id != first_id
    assert sessions.token_of(first_id) is None
    assert sessions.token_of(second_id) == token


def refused_callbacks():
    """Each way the callback is refused: a callback for a started sign-in's state, as given."""
    return {
        "states differ": lambda state: ({"state": state, "code": "c"}, {STATE_COOKIE: state + "x"}),
        "no state cookie": lambda state: ({"state": state, "code": "c"}, {"other": "1"}),
        "no state": lambda state: ({"code": "c"}, {STATE_COOKIE: state}),
        "no code": lambda state: ({"state": state}, {STATE_COOKIE: state}),
        "not waiting": lambda state: (
            {"state": state + "x", "code": "c"},
            {STATE_COOKIE: state + "x"},
        ),
        "state twice": lambda state: (
            [("state", state), ("state", state), ("code", "c")],
            {STATE_COOKIE: state},
        ),
        "code twice": lambda state: (
            [("state", state), ("code", "c"), ("code", "c")],
            {STATE_COOKIE: state},
        ),
    }


@pytest.mark.parametrize("callback", refused_callbacks().values(), ids=refused_callbacks().keys())
def test_a_callback_refused_before_the_exchange_is_a_403(
    change_manager, made_up_login_service, callback
):
    state, _nonce = started(change_manager)
    params, cookies = callback(state)
    response = called_back(change_manager, state, params, cookies)
    assert_an_error(response, 403, "sign_in_refused")
    assert made_up_login_service.posts() == []
    assert SESSION_COOKIE not in set_cookies(response)
    assert_the_state_cookie_is_cleared(response)


def test_a_callback_giving_an_error_is_refused_and_says_nothing_of_it(
    change_manager, made_up_login_service, capsys, caplog
):
    description = f"made-up-description-{secrets.token_hex(16)}"
    error = f"made-up-error-{secrets.token_hex(16)}"
    state, _nonce = started(change_manager)
    params = {"state": state, "code": "c", "error": error, "error_description": description}
    response = called_back(change_manager, state, params)
    assert_an_error(response, 403, "sign_in_refused")
    # The code beside the error isn't exchanged.
    assert made_up_login_service.posts() == []
    captured = capsys.readouterr()
    everything = "\n".join([response.text, str(response.headers), captured.out, captured.err])
    assert description not in everything + caplog.text
    assert error not in everything + caplog.text


@pytest.mark.parametrize(
    "reply",
    [
        (400, {"error": "invalid_grant"}),
        "wrong nonce",
    ],
)
def test_a_sign_in_the_login_service_or_the_check_refuses_is_a_403(
    change_manager, made_up_login_service, login_service, expires_at, reply
):
    state, nonce = started(change_manager)
    if reply == "wrong nonce":
        claims = login_service.claims(nonce=nonce + "x", exp=expires_at)
        made_up_login_service.gives_token(login_service.token(claims))
    else:
        made_up_login_service.gives(*reply)
    response = called_back(change_manager, state)
    assert_an_error(response, 403, "sign_in_refused")
    assert SESSION_COOKIE not in set_cookies(response)
    assert_the_state_cookie_is_cleared(response)


@pytest.mark.parametrize("reply", [(500, b""), (200, {"access_token": "made-up"}), OSError()])
def test_a_sign_in_that_couldnt_be_checked_is_a_503(change_manager, made_up_login_service, reply):
    state, _nonce = started(change_manager)
    if isinstance(reply, Exception):
        made_up_login_service.token_reply = reply
    else:
        made_up_login_service.gives(*reply)
    response = called_back(change_manager, state)
    assert_an_error(response, 503, "sign_in_couldnt_check")
    assert SESSION_COOKIE not in set_cookies(response)
    assert_the_state_cookie_is_cleared(response)


def test_refused_and_couldnt_check_are_told_apart_by_their_codes_alone(
    change_manager, made_up_login_service
):
    state, _nonce = started(change_manager)
    refused = called_back(change_manager, state, cookies={STATE_COOKIE: state + "x"})
    state, _nonce = started(change_manager)
    made_up_login_service.gives(500, b"")
    couldnt = called_back(change_manager, state)
    refused_error, couldnt_error = refused.json()["error"], couldnt.json()["error"]
    assert (refused_error["code"], couldnt_error["code"]) == (
        "sign_in_refused",
        "sign_in_couldnt_check",
    )
    # The message is the code's fixed text, never the reason the sign-in gave.
    state, _nonce = started(change_manager)
    other = called_back(change_manager, state, params={"state": state})
    assert other.json()["error"]["message"] == refused_error["message"]


def test_at_the_most_sessions_a_sign_in_keeps_the_session_its_cookie_named(
    signed_in, sessions, expires_at
):
    first, token = signed_in()
    first_id = set_cookies(first)[SESSION_COOKIE][0]
    for _ in range(MOST_SESSIONS - 1):
        sessions.begin(SecretValue("made-up-token-value"), expires_at)
    response, _token = signed_in(**{SESSION_COOKIE: first_id})
    assert_an_error(response, 503, "sign_in_couldnt_check")
    assert sessions.token_of(first_id) == token


def test_a_session_whose_last_second_passes_as_it_begins_is_ended_not_left(
    signed_in, sessions, wall_clock, expires_at
):
    # Each reading of the clock is half a second later, so the session begins with a second and
    # a fifth left, and has none by the time its cookie's length is read.
    wall_clock.now = expires_at - 1.2
    wall_clock.step = 0.5
    response, _token = signed_in()
    assert_an_error(response, 503, "sign_in_couldnt_check")
    assert len(sessions) == 0


def test_a_refused_callback_ends_no_session(signed_in, change_manager, sessions):
    response, token = signed_in()
    session_id = set_cookies(response)[SESSION_COOKIE][0]
    state, _nonce = started(change_manager)
    called_back(
        change_manager, state, cookies={STATE_COOKIE: state + "x", SESSION_COOKIE: session_id}
    )
    assert sessions.token_of(session_id) == token


def test_at_the_most_sessions_a_signed_in_callback_couldnt_check_and_its_code_is_spent(
    signed_in, change_manager, sessions, made_up_login_service, expires_at
):
    for _ in range(MOST_SESSIONS):
        sessions.begin(SecretValue("made-up-token-value"), expires_at)
    response, _token = signed_in()
    assert_an_error(response, 503, "sign_in_couldnt_check")
    assert SESSION_COOKIE not in set_cookies(response)
    assert_the_state_cookie_is_cleared(response)
    state = response.request.url.params["state"]
    again = called_back(change_manager, state)
    assert_an_error(again, 403, "sign_in_refused")
    assert len(made_up_login_service.posts()) == 1


def test_a_value_error_from_the_exchange_is_the_server_errors_500(
    parts, pending, sessions, caller, wardens, capsys
):
    application = change_manager_application(
        BUILD,
        sign_in_parts=dataclasses.replace(parts, outbound=WrongShape()),
        pending=pending,
        sessions=sessions,
        caller=caller,
        wardens=wardens,
    )
    client = client_of(application)
    state = set_cookies(client.get(SIGN_IN_PATH))[STATE_COOKIE][0]
    response = called_back(client, state)
    assert_an_error(response, 500, "internal_error")
    [line] = [line for line in capsys.readouterr().out.splitlines() if "server error" in line]
    assert "error_type=ValueError" in line


# Sign-out.


def test_sign_out_ends_the_session_and_clears_its_cookie(signed_in, change_manager, sessions):
    response, _token = signed_in()
    session_id = set_cookies(response)[SESSION_COOKIE][0]
    out = sent_with(
        change_manager,
        "POST",
        SIGN_OUT_PATH,
        {SESSION_COOKIE: session_id},
        headers=FROM_ITS_PAGES,
    )
    assert out.status_code == 303
    assert out.headers["location"] == HOME_PATH
    assert sessions.token_of(session_id) is None
    value, header = set_cookies(out)[SESSION_COOKIE]
    assert value == ""
    assert {"max-age": "0", "path": "/", "secure": ""}.items() <= attributes_of(header).items()


@pytest.mark.parametrize("cookies", [None, {SESSION_COOKIE: "made-up-unknown-id"}])
def test_sign_out_without_a_session_clears_the_cookie(change_manager, cookies):
    out = sent_with(change_manager, "POST", SIGN_OUT_PATH, cookies, headers=FROM_ITS_PAGES)
    assert out.status_code == 303
    assert set_cookies(out)[SESSION_COOKIE][0] == ""


@pytest.mark.parametrize(
    "origin",
    [None, "null", "https://elsewhere.example.test"],
    ids=["absent", "null", "another origin"],
)
def test_sign_out_from_another_origin_is_refused_ending_no_session_and_clearing_no_cookie(
    signed_in, change_manager, sessions, origin
):
    response, token = signed_in()
    session_id = set_cookies(response)[SESSION_COOKIE][0]
    headers = {} if origin is None else {"Origin": origin}
    out = sent_with(
        change_manager, "POST", SIGN_OUT_PATH, {SESSION_COOKIE: session_id}, headers=headers
    )
    assert_an_error(out, 403, "origin_refused")
    assert sessions.token_of(session_id) == token
    assert set_cookies(out) == {}
    headers = {name.lower(): value for name, value in out.headers.items()}
    assert NO_STORE.items() <= headers.items()


def test_sign_out_by_get_is_a_405_in_the_one_error_shape(signed_in, change_manager, sessions):
    response, token = signed_in()
    session_id = set_cookies(response)[SESSION_COOKIE][0]
    out = sent_with(change_manager, "GET", SIGN_OUT_PATH, {SESSION_COOKIE: session_id})
    assert_an_error(out, 405, "method_not_allowed")
    assert sessions.token_of(session_id) == token


# What every sign-in route's answer has, and the paths.


def every_answer(change_manager, made_up_login_service, pending, signed_in):
    """One answer of each kind the sign-in routes give."""
    answers = [signed_in()[0], sent_with(change_manager, "GET", SIGN_IN_PATH)]
    state, _nonce = started(change_manager)
    answers.append(called_back(change_manager, state, cookies={STATE_COOKIE: "x"}))
    state, _nonce = started(change_manager)
    made_up_login_service.gives(500, b"")
    answers.append(called_back(change_manager, state))
    answers.append(sent_with(change_manager, "POST", SIGN_OUT_PATH, headers=FROM_ITS_PAGES))
    for _ in range(MOST_WAITING):
        pending.begin()
    answers.append(sent_with(change_manager, "GET", SIGN_IN_PATH))
    return answers


def test_every_sign_in_routes_answer_is_never_stored_or_referred(
    change_manager, made_up_login_service, pending, signed_in
):
    answers = every_answer(change_manager, made_up_login_service, pending, signed_in)
    assert sorted(answer.status_code for answer in answers) == [303, 303, 303, 403, 503, 503]
    for answer in answers:
        headers = {name.lower(): value for name, value in answer.headers.items()}
        assert NO_STORE.items() <= headers.items()


def test_every_path_change_manager_mounts_but_the_callbacks_is_one_of_its_own(change_manager):
    mounted = {
        route.path
        for included in change_manager.app.routes
        for route in included.original_router.routes
    }
    assert [path for path in mounted - {CALLBACK_PATH} if not is_its_own(path)] == []


def test_change_managers_own_paths_are_its_routes(change_manager):
    # A route answers a GET at its path, if only to refuse the method; no route is a 404. A
    # work's page is a 404 page for a work the read doesn't hold, so it's judged by its route.
    for path in [*sorted(FIXED_PATHS), CALLBACK_PATH]:
        assert sent_with(change_manager, "GET", path).status_code != 404, path
    assert HOME_PATH in FIXED_PATHS
    mounted = {
        route.path
        for included in change_manager.app.routes
        for route in included.original_router.routes
    }
    assert [path for path in mounted if path.startswith(f"{WORKS_PATH}/")] != []


@pytest.mark.parametrize("path", ["/health/live/", CALLBACK_PATH.rstrip("/"), SIGN_IN_PATH + "/"])
def test_another_spelling_of_a_path_is_a_404_never_a_redirect(change_manager, path):
    response = sent_with(change_manager, "GET", path, params={"state": "s", "code": "c"})
    assert_an_error(response, 404, "not_found")
    assert "location" not in response.headers
