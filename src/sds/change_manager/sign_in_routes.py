"""Change Manager's sign-in routes: the start, the login service's callback, and sign-out (HQ
decision D-106; rules 23 and 30).

- `GET /sign-in` starts a sign-in: a 303 to the login service, setting the state cookie. When the
  most sign-ins are waiting, it's a 503 that couldn't check. A flood of starts can fill the pending
  sign-ins, and then every sign-in is refused until the oldest are dropped, up to `OLDEST_SECONDS`
  later. No rate limit stops that here: a limit for each caller needs the proxy's client address,
  which the entry point is for.
- `GET` at the callback's path (`SignInParts.callback_path`) finishes it, with the query's `state`
  and `code` and the state cookie. A parameter given more than once is passed as none, and so is
  the code when the login service gives an `error`; its `error` and `error_description` are never
  repeated, logged, or kept. Signed in begins a new session, then ends the one the request's
  session cookie named, if any, so no session id is ever fixed in advance, and is a 303 to `/`
  setting the session cookie. Refused is a 403; couldn't check is a 503, and so is a signed-in
  finish when no session can begin, at the most held: the code is spent, the session the cookie
  named is kept, and the person starts again. The two are told apart by
  their codes alone, never by the sign-in's reason. Whatever its answer, the state cookie is
  cleared. A refused callback ends no session, so a link from another site can't sign a person
  out.
- `POST /sign-out` ends the session the session cookie names, if any, clears the cookie, and is a
  303 to `/`. Before it reads the cookie, its request's `Origin` must be Change Manager's own
  (`sign_in_parts.from_its_own_origin`): otherwise it's a 403, ending no session and clearing no
  cookie, so another site can't sign a person out.

The routes are plain functions, so the finish's blocking POST runs on Starlette's threads. Each
answer they give has `Cache-Control: no-store` and `Referrer-Policy: no-referrer`. A
`ValueError` from the finish, a request of the wrong shape, isn't caught: the application's server
error answer gives it a 500. Both cookies are `__Host-` cookies: `Secure`, `HttpOnly`, `Path=/`,
`SameSite=Lax`, with no `Domain`. Lax, not Strict, since the callback is a navigation from the
login service's site, and Strict would leave the state cookie off it. A cookie is cleared with
`clear_cookie`, which Change Manager's pages use too. The routes log nothing.
"""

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
    from_its_own_origin,
)
from sds.identity_and_secrets.login_tokens import SignedIn
from sds.instance.web.errors import error_body

STATE_COOKIE: Final = "__Host-sign-in-state"
SESSION_COOKIE: Final = "__Host-session"
NOT_KEPT: Final = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
REFUSED: Final = "sign_in_refused"
REFUSED_MESSAGE: Final = "the sign-in was refused; sign in again"
COULDNT_CHECK: Final = "sign_in_couldnt_check"
COULDNT_CHECK_MESSAGE: Final = "the sign-in couldn't be checked; sign in again in a few minutes"
ORIGIN_REFUSED: Final = "origin_refused"
ORIGIN_REFUSED_MESSAGE: Final = "the request didn't come from Change Manager's own pages"


def sign_in_routes(
    sign_in: SignIn, sessions: Sessions, callback_path: str, origin: str
) -> APIRouter:
    """The start, the callback at `callback_path`, and sign-out, for `sign_in` and `sessions`.
    Sign-out answers only a request from `origin`, Change Manager's own."""
    routes = APIRouter()

    @routes.get(SIGN_IN_PATH)
    def start() -> Response:
        started = sign_in.start()
        if started.answer is not Started.STARTED:
            return _couldnt_check()
        response = RedirectResponse(started.address, status_code=303, headers=NOT_KEPT)
        _set_cookie(response, STATE_COOKIE, started.state, int(OLDEST_SECONDS))
        return response

    @routes.get(callback_path)
    def callback(request: Request) -> Response:
        query = request.query_params
        code = None if "error" in query else _once(query, "code")
        finished = sign_in.finish(_once(query, "state"), request.cookies.get(STATE_COOKIE), code)
        response = _answer_for(finished, request.cookies.get(SESSION_COOKIE))
        clear_cookie(response, STATE_COOKIE)
        return response

    @routes.post(SIGN_OUT_PATH)
    def sign_out(request: Request) -> Response:
        return _signed_out(request, sessions, origin)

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
        response = RedirectResponse(HOME_PATH, status_code=303, headers=NOT_KEPT)
        _set_cookie(response, SESSION_COOKIE, session_id, seconds)
        return response

    return routes


def _signed_out(request: Request, sessions: Sessions, origin: str) -> Response:
    """Ends the session the cookie names, if any, and clears the cookie, unless the request isn't
    from `origin`: then it's refused, and its cookie isn't read."""
    if not from_its_own_origin(request.headers, origin):
        return _error(403, ORIGIN_REFUSED, ORIGIN_REFUSED_MESSAGE)
    sessions.end(request.cookies.get(SESSION_COOKIE))
    response = RedirectResponse(HOME_PATH, status_code=303, headers=NOT_KEPT)
    clear_cookie(response, SESSION_COOKIE)
    return response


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
