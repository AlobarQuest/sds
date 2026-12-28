"""Change Manager's sign-in routes: the start, the login service's callback, and sign-out (HQ
decisions D-106 and D-128; rules 23 and 30).

There are two ways in, each a `Way`: the client's, which starts at `/sign-in`, comes back at the
callback's path its settings give, and has `/` as its home page; and the Warden's (`WARDENS_WAY`),
which starts at `/warden/sign-in`, comes back at `/warden/signed-in`, and has `/warden`.
Each has its own sign-in, key for its pending sign-ins, sessions, and two cookies, so a session
begun one way is never one the other way's pages read. What follows is said of either way.

- `GET` at the way's start starts a sign-in: a 303 to the login service, setting the state cookie,
  which holds the pending sign-in, sealed (`pending_sign_ins`). It takes the address to return to,
  which the sealed sign-in keeps when it's one of the way's own pages (`own_pages.OwnPages.kept`),
  and is the home page otherwise. Nothing is kept here, so however many are started, the next one
  starts. The proxy limits the requests from each address, where the landlord creates Change
  Manager (`sds.landlord.coolify`).
- `GET` at the callback's path (`SignInParts.callback_path`) finishes it, with the query's `state`
  and `code` and the state cookie. A parameter given more than once is passed as none, and so is the
  code when the login service gives an `error`; its `error` and `error_description` are never
  repeated, logged, or kept. Signed in begins a new session, then ends the one the request's session
  cookie named, if any, so no session id is ever fixed in advance, and is a 303, setting the session
  cookie, to the address the sealed sign-in kept, checked again. Refused is a 403 page; couldn't
  check is a 503 page, and so is a signed-in finish when no session can begin, at the most held: the
  code is spent, the session the cookie named is kept, and the person starts again, from a link that
  keeps the same address. The two are told apart by their status and fixed text alone, never by the
  sign-in's reason. Whatever its answer, the state cookie is cleared, so the browser holds no used
  sign-in. A refused callback ends no session, so a link from another site can't sign a person out.
- `POST /sign-out` ends the session each way's session cookie names, if any, then gives a page that
  says so and clears both cookies. Where the setting names the login service's end-session address,
  the page moves on there by itself, with a `Refresh` header, after `MOVES_ON_SECONDS`, and has a
  link that does the same. It's a page and not a redirect because the pages' policy on forms, which
  stays as it is, can stop a redirect to another host after a form's post. Nothing is sent with the
  browser: no token, and no hint of one. Without the setting, the page says that the login service
  may still be signed in. Neither says that its session ended, which Change Manager can't see.
  Before it reads the cookie, its request's `Origin` must be Change Manager's own
  (`sign_in_parts.from_its_own_origin`): otherwise it's a 403 page, ending no session and clearing
  no cookie, so another site can't sign a person out.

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
from fastapi.responses import RedirectResponse, Response
from starlette.datastructures import QueryParams

from sds.change_manager import page_text as text
from sds.change_manager.error_pages import NO_REFERRER, error_page
from sds.change_manager.own_pages import BACK, CLIENTS_PAGES, WARDENS_PAGES, OwnPages
from sds.change_manager.pages import page
from sds.change_manager.pending_sign_ins import OLDEST_SECONDS
from sds.change_manager.sessions import Sessions
from sds.change_manager.shown import escaped
from sds.change_manager.sign_in import FinishAnswer, SignIn
from sds.change_manager.sign_in_parts import (
    SIGN_OUT_PATH,
    WARDENS_CALLBACK_PATH,
    from_its_own_origin,
)
from sds.identity_and_secrets.login_tokens import SignedIn

STATE_COOKIE: Final = "__Host-sign-in-state"
SESSION_COOKIE: Final = "__Host-session"
WARDENS_STATE_COOKIE: Final = "__Host-wardens-sign-in-state"
WARDENS_SESSION_COOKIE: Final = "__Host-wardens-session"
NOT_KEPT: Final = {"Cache-Control": "no-store", **NO_REFERRER}
# How long the signed-out page is there to read before it moves on.
MOVES_ON_SECONDS: Final = 5


@dataclass(frozen=True)
class Way:
    """One way in: its pages, with where its sign-in starts, where the login service sends the
    person back, and its two cookies."""

    pages: OwnPages
    callback: str
    state_cookie: str
    session_cookie: str


def clients_way(callback_path: str) -> Way:
    """The client's way in, coming back at `callback_path`, the path of Change Manager's address."""
    return Way(CLIENTS_PAGES, callback_path, STATE_COOKIE, SESSION_COOKIE)


WARDENS_WAY: Final = Way(
    WARDENS_PAGES, WARDENS_CALLBACK_PATH, WARDENS_STATE_COOKIE, WARDENS_SESSION_COOKIE
)


def sign_in_routes(sign_in: SignIn, sessions: Sessions, way: Way) -> APIRouter:
    """The start and the callback of `way`, for `sign_in` and `sessions`."""
    routes = APIRouter()

    @routes.get(way.pages.sign_in)
    def start(request: Request) -> Response:
        started = sign_in.start(way.pages.kept(_once(request.query_params, BACK)))
        response = RedirectResponse(started.address, status_code=303, headers=NOT_KEPT)
        _set_cookie(response, way.state_cookie, started.sealed, OLDEST_SECONDS)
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
            return _said(403, text.SIGN_IN_REFUSED, way.pages, finished)
        if finished.token is None or finished.expires_at is None:
            return _couldnt_check(finished)
        session_id = sessions.begin(finished.token, finished.expires_at)
        if session_id is None:
            return _couldnt_check(finished)
        seconds = sessions.seconds_left(session_id)
        if not seconds:
            # It ended as it began: none is left that no cookie names.
            sessions.end(session_id)
            return _couldnt_check(finished)
        sessions.end(earlier)
        response = RedirectResponse(way.pages.kept(finished.back), 303, headers=NOT_KEPT)
        _set_cookie(response, way.session_cookie, session_id, seconds)
        return response

    def _couldnt_check(finished: FinishAnswer) -> Response:
        return _said(503, text.SIGN_IN_COULDNT_CHECK, way.pages, finished)

    return routes


def sign_out_route(
    origin: str, signed_in: tuple[tuple[Sessions, Way], ...], end_session: str | None
) -> APIRouter:
    """Sign-out, answering only a request from `origin`, Change Manager's own: it ends the session
    each of `signed_in`'s ways' cookies names in its sessions, and clears each cookie. The page then
    moves on to `end_session`, the login service's address that ends its own, when there's one."""
    routes = APIRouter()

    @routes.post(SIGN_OUT_PATH)
    def sign_out(request: Request) -> Response:
        used = tuple(way.pages for _, way in signed_in if way.session_cookie in request.cookies)
        pages = used or (CLIENTS_PAGES,)
        if not from_its_own_origin(request.headers, origin):
            return error_page(403, text.SIGN_OUT_REFUSED, pages[0])
        # The sessions end first, whatever happens to the page or at the login service.
        for sessions, way in signed_in:
            sessions.end(request.cookies.get(way.session_cookie))
        response = _signed_out_page(pages, end_session)
        for _sessions, way in signed_in:
            clear_cookie(response, way.session_cookie)
        return response

    return routes


def _signed_out_page(pages: tuple[OwnPages, ...], end_session: str | None) -> Response:
    """That the person is signed out here, what's known of the login service, and a link to sign in
    again by each way in they'd used."""
    said, links = text.LOGIN_SERVICE_NOT_ENDED, []
    if end_session is not None:
        said = text.LOGIN_SERVICE_NEXT
        links = [f'<a href="{escaped(end_session)}">{text.TO_THE_LOGIN_SERVICE}</a>']
    links += [each.sign_in_link() for each in pages]
    body = f"<p>{text.SIGNED_OUT_NOW}</p><p>{said}</p>{''.join(f'<p>{link}</p>' for link in links)}"
    response = page(200, pages[0].title, body, signed_in=False)
    response.headers.update(NO_REFERRER)
    if end_session is not None:
        response.headers["Refresh"] = f"{MOVES_ON_SECONDS};url={end_session}"
    return response


def _once(query: QueryParams, name: str) -> str | None:
    """The query's one `name`, or None when it's given no times or more than once."""
    given = query.getlist(name)
    return given[0] if len(given) == 1 else None


def _said(status: int, said: str, pages: OwnPages, finished: FinishAnswer) -> Response:
    """A page that says the sign-in didn't finish, with a link that starts another, for the same
    address."""
    return error_page(status, said, pages, pages.sign_in_link(finished.back))


def _set_cookie(response: Response, name: str, value: str, seconds: int) -> None:
    response.set_cookie(
        name, value, max_age=seconds, path="/", secure=True, httponly=True, samesite="lax"
    )


def clear_cookie(response: Response, name: str) -> None:
    """Clears the cookie `name`, with the attributes it was set with."""
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="lax")
