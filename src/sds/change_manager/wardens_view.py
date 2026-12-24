"""The Warden's view in Change Manager: the Warden's sign-in, kept apart from the client's, and the
Warden's pages, for viewing only (HQ decisions D-128, D-129, and D-131; rules 23, 26, and 30).

The Warden signs in at the login service Change Manager's settings name, as the Warden's view, by
the client's PKCE sign-in (`sign_in_routes.WARDENS_WAY`, `sign_in_parts.wardens_sign_in_parts`).
`WardensSignIn` holds that sign-in's parts, its pending sign-ins, and its sessions, apart from the
client's: a client's session is never in the Warden's sessions, nor the Warden's in the client's,
so the client's pages never reach the Warden's reads and the Warden's session never reaches
the client's works or answer forms (rule 26).

`GET /warden` is the list of this client's works. Signed out, or with a client's session, it's a
page that links to the Warden's sign-in, and reads nothing; so is every page of the view. Signed in
as the Warden, it reads a page of the works by the instance's Warden's reads (`wire.WARDENS_READS`)
with the Warden's token: each onboarding proposed, linked to its page, then every work that waits
for a person, the client or the Warden, then the page's works, newest first, each with its member
and whom it waits for, linked to its page, and each work met that couldn't be read. `?page=<number>`
says which page, as on the client's (`page_routes`).

`GET /warden/works/{work}` is one work with its record, from a read of that work alone: its member,
where it stands, each proposal version's fingerprint and parts, and what happened.
`GET /warden/onboarding/{member}` is the onboarding proposed for a member (D-174), from a read of it
alone: its fingerprint, footprint, what's missing, each feature's readiness, and the client's
answer, or that there's none. A name with no work or no onboarding is a 404 page.

No page has a form but sign-out, nor anything that answers, approves, accepts, closes, retries, or
lifts: in Phase 2 the Warden's view is for viewing. A login the instance refuses ends the Warden's
session and clears its cookie; another refusal is fixed text; a read that couldn't check is a 503
that lists no work, never an empty list, and so is a work that couldn't be read. The pages never
show the token or the session's id, and log nothing: the caller logs the read.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from fastapi import APIRouter, Request
from fastapi.responses import Response

from sds.change_manager import page_text as text
from sds.change_manager.caller import Caller, Exposure, ReadAnswer, Work
from sds.change_manager.onboarding_pages import wardens_onboarding
from sds.change_manager.page_routes import NONE_BY_THE_NAME, page_asked
from sds.change_manager.pages import (
    entries_shown,
    escaped,
    link_under,
    linked,
    no_works,
    page,
    page_links,
    place_shown,
    unread_list,
    version_shown,
    why_unread,
    works_list,
)
from sds.change_manager.pending_sign_ins import PendingSignIns
from sds.change_manager.reading import ListedOnboarding, ListedWork, Page, UnreadWork
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import (
    ONBOARDING_PATH,
    WARDENS_PATH,
    WARDENS_SIGN_IN_PATH,
    WORKS_PATH,
    SignInParts,
)
from sds.change_manager.sign_in_routes import WARDENS_SESSION_COOKIE, clear_cookie
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.wire import THE_CLIENT, THE_WARDEN, WARDENS_READS
from sds.intake.answers import Refusal, Taken

WARDENS_WORKS_PATH: Final = f"{WARDENS_PATH}{WORKS_PATH}"
WARDENS_ONBOARDING_PATH: Final = f"{WARDENS_PATH}{ONBOARDING_PATH}"
WAITS_FOR_TEXT: Final = {
    THE_CLIENT: f" {text.WAITS_FOR_THE_CLIENT}",
    THE_WARDEN: f" {text.WAITS_FOR_THE_WARDEN}",
    None: "",
}


@dataclass(frozen=True)
class WardensSignIn:
    """The Warden's sign-in: its parts, its pending sign-ins, and its sessions."""

    parts: SignInParts
    pending: PendingSignIns
    sessions: Sessions


def wardens_page_routes(caller: Caller, sessions: Sessions) -> APIRouter:
    """The Warden's pages, reading through `caller` for the Warden `sessions` holds."""
    pages = _WardensPages(caller, sessions)
    routes = APIRouter()
    for path, shown in (
        (WARDENS_PATH, pages.all_work),
        (f"{WARDENS_WORKS_PATH}/{{work:path}}", pages.one_work),
        (f"{WARDENS_ONBOARDING_PATH}/{{member:path}}", pages.one_onboarding),
    ):
        routes.add_api_route(path, pages.signed_in(shown), methods=["GET"])
    return routes


class _WardensPages:
    def __init__(self, caller: Caller, sessions: Sessions) -> None:
        self._caller = caller
        self._sessions = sessions

    def signed_in(
        self, shown: Callable[[Request, SecretValue], Response | ReadAnswer[Any]]
    ) -> Callable[[Request], Response]:
        """The route that gives what `shown` makes with the Warden's token, or, signed out, the
        page to sign in. A read that gave nothing is its answer's page."""

        def route(request: Request) -> Response:
            session_id = request.cookies.get(WARDENS_SESSION_COOKIE)
            token = self._sessions.token_of(session_id)
            if token is None:
                return _signed_out(200, text.WARDENS_SIGNED_OUT)
            given = shown(request, token)
            return given if isinstance(given, Response) else self._not_read(given, session_id)

        return route

    def all_work(self, request: Request, token: SecretValue) -> Response | ReadAnswer[Page]:
        number = page_asked(request)
        if number is None:
            return _said(400, text.NO_SUCH_PAGE)
        read = self._caller.read_page(WARDENS_READS, token, number)
        if read.given is None:
            return read
        if number > read.given.pages:
            return _said(404, text.NO_SUCH_PAGE)
        return _all_work(read.given)

    def one_work(self, request: Request, token: SecretValue) -> Response | ReadAnswer[Any]:
        name = request.path_params["work"]
        if link_under(WARDENS_WORKS_PATH, name) is None:
            return _said(404, text.WARDENS_NO_SUCH_WORK)
        read = self._caller.read_work(WARDENS_READS, token, name)
        if read.refusal in NONE_BY_THE_NAME or isinstance(read.given, Exposure):
            return _said(404, text.WARDENS_NO_SUCH_WORK)
        if read.given is None:
            return read
        if isinstance(read.given, UnreadWork):
            return _said(503, f"{text.WORK_COULDNT_BE_READ} {why_unread(read.given)}")
        return _one_work(read.given)

    def one_onboarding(self, request: Request, token: SecretValue) -> Response | ReadAnswer[Any]:
        member = request.path_params["member"]
        if link_under(WARDENS_ONBOARDING_PATH, member) is None:
            return _said(404, text.WARDENS_NO_SUCH_ONBOARDING)
        read = self._caller.read_onboarding(WARDENS_READS, token, member)
        if read.refusal in NONE_BY_THE_NAME:
            return _said(404, text.WARDENS_NO_SUCH_ONBOARDING)
        if read.given is None:
            return read
        return page(
            200, text.WARDENS_TITLE, wardens_onboarding(read.given) + _back(), signed_in=True
        )

    def _not_read(self, read: ReadAnswer[Any], session_id: str | None) -> Response:
        if read.refusal is Refusal.LOGIN_REFUSED:
            self._sessions.end(session_id)
            response = _signed_out(403, text.WARDENS_LOGIN_ENDED)
            clear_cookie(response, WARDENS_SESSION_COOKIE)
            return response
        if read.taken is Taken.REFUSED:
            return _said(409, text.WARDENS_REFUSED)
        return _said(503, text.WARDENS_COULDNT_READ)


def _signed_out(status: int, said: str) -> Response:
    link = f'<a href="{WARDENS_SIGN_IN_PATH}">{text.WARDENS_SIGN_IN}</a>'
    body = f"<p>{escaped(said)}</p><p>{link}</p>"
    return page(status, text.WARDENS_TITLE, body, signed_in=False)


def _said(status: int, said: str) -> Response:
    """A page that says `said`, fixed text, with a link to the list."""
    return page(status, text.WARDENS_TITLE, f"<p>{escaped(said)}</p>{_back()}", signed_in=True)


def _back() -> str:
    return f'<p><a href="{WARDENS_PATH}">{text.WARDENS_BACK}</a></p>'


def _all_work(listed: Page) -> Response:
    works = works_list(text.WARDENS_ALL_WORKS, listed.works, _listed)
    works = works or no_works(listed, text.WARDENS_NO_WORKS)
    body = (
        f"<h2>{text.WARDENS_ONBOARDINGS}</h2>{_onboardings(listed.onboardings)}"
        f"{works_list(text.WARDENS_WAITING, listed.waiting, _listed)}{works}"
        f"{page_links(WARDENS_PATH, listed)}{unread_list(listed.unread)}"
    )
    return page(200, text.WARDENS_TITLE, body, signed_in=True)


def _onboardings(onboardings: tuple[ListedOnboarding, ...]) -> str:
    if not onboardings:
        return f"<p>{text.WARDENS_NO_ONBOARDINGS}</p>"
    items = "".join(
        f"<li>{linked(link_under(WARDENS_ONBOARDING_PATH, each.member), each.member)}."
        f"{WAITS_FOR_TEXT[THE_CLIENT if each.may_answer else None]}</li>"
        for each in onboardings
    )
    return f"<ul>{items}</ul>"


def _listed(work: ListedWork) -> str:
    name = linked(link_under(WARDENS_WORKS_PATH, work.work), work.work)
    return f"{name}: {escaped(_member(work.member))}.{WAITS_FOR_TEXT[work.waits_for]}"


def _member(member: str | None) -> str:
    return text.WARDENS_THE_INSTANCE if member is None else member


def _one_work(work: Work) -> Response:
    """One work and its record, with no form."""
    versions = "".join(
        f"<section><h3>{text.VERSION} {version.number}</h3>{version_shown(version)}</section>"
        for version in work.versions
    )
    body = (
        f"<p>{escaped(work.client)}: {escaped(_member(work.member))}</p>"
        f"<h2>{text.WHERE_IT_STANDS}</h2>{place_shown(work.place)}"
        f"<h2>{text.VERSIONS}</h2>{versions or f'<p>{text.NO_VERSIONS}</p>'}"
        f"<h2>{text.WHAT_HAPPENED}</h2>{entries_shown(work)}{_back()}"
    )
    return page(200, work.work, body, signed_in=True)
