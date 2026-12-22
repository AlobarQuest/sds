"""The Warden's view in Change Manager under test: the Warden's sign-in at the made-up login
service, as the Warden's view, and the Warden's page, against the made-up instance.

The Warden's sessions and pending sign-ins are their own, apart from the client's
(`tests/change_manager/conftest.py`'s `wardens`). A session is begun directly for a page's tests,
holding a token made when the tests run; a sign-in's tests sign in through the routes, with a token
the made-up login service signs for the Warden's view.
"""

import secrets
import time
from urllib.parse import parse_qs, urlsplit

import pytest

from sds.change_manager.sign_in_parts import (
    WARDENS_CALLBACK_PATH,
    WARDENS_PATH,
    WARDENS_SIGN_IN_PATH,
)
from sds.change_manager.sign_in_routes import (
    SESSION_COOKIE,
    WARDENS_SESSION_COOKIE,
    WARDENS_STATE_COOKIE,
)
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.wardens_login.conftest import THE_WARDENS_LOGIN, WARDENS_AUDIENCE

LIFETIME = 600


@pytest.fixture
def wardens_token():
    return SecretValue(f"made-up-wardens-token-{secrets.token_hex(16)}")


@pytest.fixture
def wardens_session(wardens_sessions, wardens_token):
    """A Warden's session holding the Warden's token, by its id."""
    return wardens_sessions.begin(wardens_token, int(time.time()) + LIFETIME)


@pytest.fixture
def clients_session(sessions, token):
    """A client's session holding the client's token, by its id."""
    return sessions.begin(token, int(time.time()) + LIFETIME)


def got(change_manager, path, **cookies):
    """A GET of `path` with exactly `cookies`, by name, and none the client kept."""
    change_manager.cookies.clear()
    pairs = "; ".join(f"{name}={value}" for name, value in cookies.items())
    return change_manager.get(path, headers={"Cookie": pairs} if pairs else {})


def as_the_warden(session):
    return {WARDENS_SESSION_COOKIE: session}


def as_the_client(session):
    return {SESSION_COOKIE: session}


def wardens_id_token(login_service, nonce, **changed):
    claims = {"aud": WARDENS_AUDIENCE, "sub": THE_WARDENS_LOGIN, "nonce": nonce} | changed
    return login_service.token(login_service.claims(**claims))


@pytest.fixture
def wardens_sign_in(change_manager, made_up_login_service, login_service):
    """Sign in at the Warden's sign-in, the login service giving the ID token `token_for(nonce)`
    makes, the Warden's unless another is given; gives the callback's response."""

    def sign_in(token_for=None):
        change_manager.cookies.clear()
        start = change_manager.get(WARDENS_SIGN_IN_PATH)
        assert start.status_code == 303
        query = parse_qs(urlsplit(start.headers["location"]).query)
        state, nonce = query["state"][0], query["nonce"][0]
        made = (token_for or (lambda n: wardens_id_token(login_service, n)))(nonce)
        made_up_login_service.gives_token(made)
        change_manager.cookies.clear()
        return change_manager.get(
            WARDENS_CALLBACK_PATH,
            params={"state": state, "code": "made-up-code-1"},
            headers={"Cookie": f"{WARDENS_STATE_COOKIE}={start.cookies[WARDENS_STATE_COOKIE]}"},
        )

    return sign_in


__all__ = ["WARDENS_PATH"]
