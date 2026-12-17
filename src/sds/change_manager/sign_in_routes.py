"""Change Manager's sign-in routes: the start, the login service's callback, and sign-out (HQ
decisions D-106 and D-128; rules 23 and 30).

There are two ways in, each a `Way`: the client's, which starts at `/sign-in`, comes back at the
callback's path its settings give, and lands on `/`; and the Warden's (`WARDENS_WAY`), which starts
at `/warden/sign-in`, comes back at `/warden/signed-in`, and lands on the Warden's page, `/warden`.
Each has its own sign-in, pending sign-ins, sessions, and two cookies, so a session begun one way is
never one the other way's pages read. What follows is said of either way.

- `GET` at the way's start starts a sign-in: a 303 to the login service, setting the state cookie.
  When the most sign-ins are waiting, it's a 503 that couldn't check. A flood of starts can fill the
  pending sign-ins, and then every sign-in is refused until the oldest are dropped, up to
  `OLDEST_SECONDS` later. No rate limit stops that here: a limit for each caller needs the proxy's
  client address, which the entry point is for.
- `GET` at the callback's path (`SignInParts.callback_path`) finishes it, with the query's `state`
  and `code` and the state cookie. A parameter given more than once is passed as none, and so is the
  code when the login service gives an `error`; its `error` and `error_description` are never
  repeated, logged, or kept. Signed in begins a new session, then ends the one the request's session
  cookie named, if any, so no session id is ever fixed in advance, and is a 303 to the way's landing
  page setting the session cookie. Refused is a 403; couldn't check is a 503, and so is a signed-in
  finish when no session can begin, at the most held: the code is spent, the session the cookie
  named is kept, and the person starts again. The two are told apart by their codes alone, never by
  the sign-in's reason. Whatever its answer, the state cookie is cleared. A refused callback ends no
  session, so a link from another site can't sign a person out.
- `POST /sign-out` ends the session each way's session cookie names, if any, clears both cookies,
  and is a 303 to `/`. Before it reads the cookie, its request's `Origin` must be Change Manager's
  own (`sign_in_parts.from_its_own_origin`): otherwise it's a 403, ending no session and clearing no
  cookie, so another site can't sign a person out.

The routes are plain functions, so the finish's blocking POST runs on Starlette's threads. Each
answer they give has `Cache-Control: no-store` and `Referrer-Policy: no-referrer`. A
`ValueError` from the finish, a request of the wrong shape, isn't caught: the application's server
error answer gives it a 500. Every cookie is a `__Host-` cookie: `Secure`, `HttpOnly`, `Path=/`,
`SameSite=Lax`, with no `Domain`. Lax, not Strict, since the callback is a navigation from the
login service's site, and Strict would leave the state cookie off it. A cookie is cleared with
`clear_cookie`, which Change Manager's pages use too. The routes log nothing.
"""

from dataclasses import dataclass
from typing import Final

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.datastructures import QueryParams

from sds.change_manager.pending_sign_ins import OLDEST_SECONDS
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in import FinishAnswer, SignIn, Started
from sds.change_manager.sign_in_parts import (
    HOME_PATH,
    SIGN_IN_PATH,
    SIGN_OUT_PATH,
    WARDENS_CALLBACK_PATH,
    WARDENS_PATH,
    WARDENS_SIGN_IN_PATH,
    from_its_own_origin,
)
from sds.identity_and_secrets.login_tokens import SignedIn
from sds.instance.web.errors import error_body

STATE_COOKIE: Final = "__Host-sign-in-state"
SESSION_COOKIE: Final = "__Host-session"
WARDENS_STATE_COOKIE: Final = "__Host-wardens-sign-in-state"
WARDENS_SESSION_COOKIE: Final = "__Host-wardens-session"
NOT_KEPT: Final = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
REFUSED: Final = "sign_in_refused"
REFUSED_MESSAGE: Final = "the sign-in was refused; sign in again"
COULDNT_CHECK: Final = "sign_in_couldnt_check"
COULDNT_CHECK_MESSAGE: Final = "the sign-in couldn't be checked; sign in again in a few minutes"
ORIGIN_REFUSED: Final = "origin_refused"
ORIGIN_REFUSED_MESSAGE: Final = "the request didn't come from Change Manager's own pages"


@dataclass(frozen=True)
class Way:
    """One way in: where its sign-in starts, where the login service sends the person back, its two
    cookies, and where a signed-in person lands."""

    start: str
    callback: str
    state_cookie: str
    session_cookie: str
    landing: str


def clients_way(callback_path: str) -> Way:
    """The client's way in, coming back at `callback_path`, the path of Change Manager's address."""
    return Way(SIGN_IN_PATH, callback_path, STATE_COOKIE, SESSION_COOKIE, HOME_PATH)


WARDENS_WAY: Final = Way(
    WARDENS_SIGN_IN_PATH,
    WARDENS_CALLBACK_PATH,
    WARDENS_STATE_COOKIE,
    WARDENS_SESSION_COOKIE,
    WARDENS_PATH,
)


def sign_in_routes(sign_in: SignIn, sessions: Sessions, way: Way) -> APIRouter:
    """The start and the callback of `way`, for `sign_in` and `sessions`."""
    routes = APIRouter()

    @routes.get(way.start)
    def start() -> Response:
        started = sign_in.start()
        if started.answer is not Started.STARTED:
            return _couldnt_check()
        response = RedirectResponse(started.address, status_code=303, headers=NOT_KEPT)
        _set_cookie(response, way.state_cookie, started.state, int(OLDEST_SECONDS))
        return response

    @routes.get(way.callback)
    def callback(request: Request) -> Response:
        query = request.query_params
        code = None if "error" in query else _once(query, "code")
        cookies = request.cookies
        finished = sign_in.finish(_once(query, "state"), cookies.get(way.state_cookie), code)
        response = _answer_for(finished, cookies.get(way.session_cookie))
        clear_cookie(response, way.state_cookie)
        return response

    def _answer_for(finished: FinishAnswer, earlier: str | None) -> Response:
        if finished.answer is SignedIn.REFUSED:
            return _error(403, REFUSED, REFUSED_MESSAGE)
        if finished.token is None or finished.expires_at is None:
            return _couldnt_check()
        session_id = sessions.begin(finished.token, finished.expires_at)
        if session_id is None:
            return _couldnt_check()
        seconds = sessions.seconds_left(session_id)
        if not seconds:
            # It ended as it began: none is left that no cookie names.
            sessions.end(session_id)
            return _couldnt_check()
        sessions.end(earlier)
        response = RedirectResponse(way.landing, status_code=303, headers=NOT_KEPT)
        _set_cookie(response, way.session_cookie, session_id, seconds)
        return response

    return routes


def sign_out_route(origin: str, signed_in: tuple[tuple[Sessions, str], ...]) -> APIRouter:
    """Sign-out, answering only a request from `origin`, Change Manager's own: it ends the session
    each of `signed_in`'s cookies names in its sessions, and clears each cookie."""
    routes = APIRouter()

    @routes.post(SIGN_OUT_PATH)
    def sign_out(request: Request) -> Response:
        if not from_its_own_origin(request.headers, origin):
            return _error(403, ORIGIN_REFUSED, ORIGIN_REFUSED_MESSAGE)
        response = RedirectResponse(HOME_PATH, status_code=303, headers=NOT_KEPT)
        for sessions, cookie in signed_in:
            sessions.end(request.cookies.get(cookie))
            clear_cookie(response, cookie)
        return response

    return routes


def _once(query: QueryParams, name: str) -> str | None:
    """The query's one `name`, or None when it's given no times or more than once."""
    given = query.getlist(name)
    return given[0] if len(given) == 1 else None


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(error_body(code, message), status_code=status, headers=NOT_KEPT)


def _couldnt_check() -> JSONResponse:
    return _error(503, COULDNT_CHECK, COULDNT_CHECK_MESSAGE)


def _set_cookie(response: Response, name: str, value: str, seconds: int) -> None:
    response.set_cookie(
        name, value, max_age=seconds, path="/", secure=True, httponly=True, samesite="lax"
    )


def clear_cookie(response: Response, name: str) -> None:
    """Clears the cookie `name`, with the attributes it was set with."""
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="lax")
