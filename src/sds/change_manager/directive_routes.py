"""The routes of the client's directives and version limits (rules 7, 21, 23, 30, and 31).

- `GET /directives`: each onboarded member's directives, version limits, and switched-off house
  rules, with the forms that change them (`directive_pages`), from a read of them. Signed out, it's
  the 401 page the client's other pages give. A read that couldn't check is a 503 that says so, and
  never a page with nothing set.
- `POST /directives/change`: one change, through the client's other forms' checks in their order
  (`posted_form`): the request's `Origin`, or a 403; the session, or a 401; the body, as a form, or
  a 400, or a 413 over its cap. Then what's in force is read again, and nothing is sent unless that
  read shows the member: a read that couldn't check, or a member the instance couldn't read, is a
  503, and a member it doesn't give is a 404. The change goes
  with the count of changes the form posted, never the count just read, so one made on an old page
  is the instance's to refuse.

Stored is a 303 to the page. Refused is a 409 in fixed text; for a page that's out of date, it says
to look at the page again, and for a version limit set as a dependency's first when it has had one,
that it's on the page already. A change that couldn't check says that SDS can't tell whether it was
recorded, whether it was sent or the read before it failed: the same form may have been sent before,
and stored. A login the instance refuses ends the session, as on every page, and says that nothing
was recorded when it was a change that was refused. No page
repeats what was typed, and the routes log nothing: the caller logs each call's path, status, and
answer.
"""

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from sds.change_manager import directive_text as text
from sds.change_manager import page_text
from sds.change_manager.caller import Caller, PartChange
from sds.change_manager.directive_pages import (
    CHANGE_PATH,
    directives_message,
    directives_page,
    posted_change,
)
from sds.change_manager.page_routes import SENT_LOGIN_ENDED, login_ended, signed_out
from sds.change_manager.pages import PAGE_HEADERS, message
from sds.change_manager.posted_form import form_body
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import DIRECTIVES_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.wire import CLIENTS_READS
from sds.intake.answers import Refusal, Taken


def directive_routes(caller: Caller, sessions: Sessions, origin: str) -> APIRouter:
    """The page and its change, reading and sending through `caller`, for the person `sessions`
    holds. A change is taken only from `origin`, Change Manager's own."""
    directives = _Directives(caller, sessions, origin)
    routes = APIRouter()
    routes.add_api_route(DIRECTIVES_PATH, directives.shown, methods=["GET"])
    routes.add_api_route(CHANGE_PATH, directives.change, methods=["POST"])
    return routes


class _Directives:
    def __init__(self, caller: Caller, sessions: Sessions, origin: str) -> None:
        self._caller = caller
        self._sessions = sessions
        self._origin = origin

    def shown(self, request: Request) -> Response:
        session_id = request.cookies.get(SESSION_COOKIE)
        token = self._sessions.token_of(session_id)
        if token is None:
            return signed_out()
        read = self._caller.read_parts(CLIENTS_READS, token)
        if read.given is None:
            if read.refusal is None:
                return directives_message(503, text.COULDNT_READ)
            return self._refused(read.refusal, session_id, page_text.LOGIN_ENDED)
        return directives_page(read.given)

    async def change(self, request: Request) -> Response:
        given = await form_body(
            request,
            origin=self._origin,
            sessions=self._sessions,
            cookie=SESSION_COOKIE,
            says=message,
        )
        if isinstance(given, Response):
            return given
        token, session_id, body = given
        posted = posted_change(body)
        if posted is None:
            return directives_message(400, page_text.NOT_A_FORM)
        return await run_in_threadpool(self._changed, token, session_id, posted)

    def _changed(self, token: SecretValue, session_id: str | None, posted: PartChange) -> Response:
        """What's in force read again, and the change sent only when that shows the member."""
        read = self._caller.read_parts(CLIENTS_READS, token)
        if read.given is None:
            if read.refusal is None:
                return directives_message(503, text.CANT_TELL)
            return self._refused(read.refusal, session_id)
        member = next((each for each in read.given if each.member == posted.member), None)
        if member is None:
            return directives_message(404, text.NO_SUCH_MEMBER)
        if member.parts is None:
            return directives_message(503, text.CANT_TELL)
        given = self._caller.change_part(token, posted)
        if given.taken is Taken.STORED:
            return RedirectResponse(DIRECTIVES_PATH, 303, headers=PAGE_HEADERS)
        if given.refusal is None:
            return directives_message(503, text.CANT_TELL)
        if given.refusal is Refusal.CHANGED_SINCE and posted.changes == 0 and posted.below:
            return directives_message(409, text.ALREADY_LISTED)
        return self._refused(given.refusal, session_id)

    def _refused(
        self, refusal: Refusal, session_id: str | None, ended: str = SENT_LOGIN_ENDED
    ) -> Response:
        """The refusal's page. `ended` is what it says when the login was refused."""
        if refusal is Refusal.LOGIN_REFUSED:
            return login_ended(self._sessions, session_id, ended)
        return directives_message(409, text.REFUSED[refusal])
