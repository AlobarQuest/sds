"""The Warden's view in Change Manager: the Warden's sign-in, kept apart from the client's, and the
Warden's page, for viewing only (HQ decisions D-128, D-129, and D-131; rules 23, 26, and 30).

The Warden signs in at the login service Change Manager's settings name, as the Warden's view, by
the client's PKCE sign-in (`sign_in_routes.WARDENS_WAY`, `sign_in_parts.wardens_sign_in_parts`).
`WardensSignIn` holds that sign-in's parts, its pending sign-ins, and its sessions, apart from the
client's: a client's session is never in the Warden's sessions, nor the Warden's in the client's,
so the client's pages never reach the Warden's page's read and the Warden's session never reaches
the client's works or answer forms (rule 26).

`GET /warden` is the Warden's page. Signed out, or with a client's session, it's a page that links
to the Warden's sign-in, and reads nothing. Signed in as the Warden, it reads the instance's
Warden's read (`Caller.wardens_read`) with the Warden's token, and shows every work of this client,
each with its record: its member, where it stands, each proposal version's fingerprint and parts,
and what happened, then each work that couldn't be read. Before them it shows each onboarding
proposed (D-174): its fingerprint, footprint, what's missing, each feature's readiness, and the
client's answer, or that there's none, with no form. It has no form but sign-out, and nothing
that answers, approves, accepts, closes, retries, or lifts: in Phase 2 the Warden's view is for
viewing. A login the instance refuses ends the Warden's session and clears its cookie; another
refusal is fixed text; a read that couldn't check is a 503 that lists no work, never an empty list.
The page never shows the token or the session's id, and logs nothing: the caller logs the read.
"""

from dataclasses import dataclass

from fastapi import APIRouter, Request
from fastapi.responses import Response

from sds.change_manager import page_text as text
from sds.change_manager.caller import Caller, Onboarding, Work
from sds.change_manager.onboarding_pages import wardens_onboarding
from sds.change_manager.pages import (
    entries_shown,
    escaped,
    page,
    place_shown,
    unread_list,
    version_shown,
)
from sds.change_manager.pending_sign_ins import PendingSignIns
from sds.change_manager.reading import UnreadWork
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import WARDENS_PATH, WARDENS_SIGN_IN_PATH, SignInParts
from sds.change_manager.sign_in_routes import WARDENS_SESSION_COOKIE, clear_cookie
from sds.intake.answers import Refusal, Taken


@dataclass(frozen=True)
class WardensSignIn:
    """The Warden's sign-in: its parts, its pending sign-ins, and its sessions."""

    parts: SignInParts
    pending: PendingSignIns
    sessions: Sessions


def wardens_page_routes(caller: Caller, sessions: Sessions) -> APIRouter:
    """The Warden's page, reading through `caller` for the Warden `sessions` holds."""
    routes = APIRouter()

    @routes.get(WARDENS_PATH)
    def wardens_page(request: Request) -> Response:
        session_id = request.cookies.get(WARDENS_SESSION_COOKIE)
        token = sessions.token_of(session_id)
        if token is None:
            return _signed_out(200, text.WARDENS_SIGNED_OUT)
        read = caller.wardens_read(token)
        if read.taken is Taken.STORED:
            return _all_work(read.works, read.unread, read.onboardings)
        if read.refusal is Refusal.LOGIN_REFUSED:
            sessions.end(session_id)
            response = _signed_out(403, text.WARDENS_LOGIN_ENDED)
            clear_cookie(response, WARDENS_SESSION_COOKIE)
            return response
        if read.taken is Taken.REFUSED:
            return page(409, text.WARDENS_TITLE, f"<p>{text.WARDENS_REFUSED}</p>", signed_in=True)
        return page(503, text.WARDENS_TITLE, f"<p>{text.WARDENS_COULDNT_READ}</p>", signed_in=True)

    return routes


def _signed_out(status: int, said: str) -> Response:
    link = f'<a href="{WARDENS_SIGN_IN_PATH}">{text.WARDENS_SIGN_IN}</a>'
    body = f"<p>{escaped(said)}</p><p>{link}</p>"
    return page(status, text.WARDENS_TITLE, body, signed_in=False)


def _all_work(
    works: tuple[Work, ...], unread: tuple[UnreadWork, ...], onboardings: tuple[Onboarding, ...]
) -> Response:
    shown = "".join(_work(work) for work in works)
    if not works and not unread:
        shown = f"<p>{text.WARDENS_NO_WORKS}</p>"
    proposed = "".join(wardens_onboarding(onboarding) for onboarding in onboardings)
    proposed = proposed or f"<p>{text.WARDENS_NO_ONBOARDINGS}</p>"
    body = f"<h2>{text.WARDENS_ONBOARDINGS}</h2>{proposed}{shown}{unread_list(unread)}"
    return page(200, text.WARDENS_TITLE, body, signed_in=True)


def _work(work: Work) -> str:
    """One work and its record, with no form."""
    member = text.WARDENS_THE_INSTANCE if work.member is None else work.member
    versions = "".join(
        f"<section><h4>{text.VERSION} {version.number}</h4>{version_shown(version)}</section>"
        for version in work.versions
    )
    return (
        f"<section><h2>{escaped(work.work)}</h2>"
        f"<p>{escaped(work.client)}: {escaped(member)}</p>"
        f"<h3>{text.WHERE_IT_STANDS}</h3>{place_shown(work.place)}"
        f"<h3>{text.VERSIONS}</h3>{versions or f'<p>{text.NO_VERSIONS}</p>'}"
        f"<h3>{text.WHAT_HAPPENED}</h3>{entries_shown(work)}</section>"
    )
