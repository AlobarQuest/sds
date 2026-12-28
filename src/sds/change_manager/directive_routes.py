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

- `POST /directives/change/again`: back to the form with what was typed in a version limit's form,
  after a page said that it wasn't taken (`typed_text`). Through the same checks in the same order;
  then it's the page, from a read of it now, with the text in the form's boxes. It sends no change.

Stored is a 303 to the page. Refused is a 409 in fixed text; for a page that's out of date, it says
to look at the page again, and for a version limit set as a dependency's first when it has had one,
that it's on the page already. A change that couldn't check says that SDS can't tell whether it was
recorded, whether it was sent or the read before it failed: the same form may have been sent before,
and stored. A login the instance refuses ends the session, as on every page, and says that nothing
was recorded when it was a change that was refused. The page itself, refused, says so and nothing of
recording. A page that says a change wasn't taken holds what the client typed, for them alone; it's
in no address, cookie, header, or log. The routes log nothing: the caller logs each call's path,
status, and answer.
"""

from collections.abc import Callable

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
    limit_again,
    limit_boxes,
    limit_typed,
    posted_change,
)
from sds.change_manager.page_routes import SENT_LOGIN_ENDED, login_ended, not_signed_in
from sds.change_manager.pages import PAGE_HEADERS
from sds.change_manager.parts_reading import MemberParts
from sds.change_manager.posted_form import Visit, form_body, visit_of
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import DIRECTIVES_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE
from sds.change_manager.typed_text import AGAIN, NOTHING_TYPED, Boxes
from sds.instance.web.wire import CLIENTS_READS
from sds.intake.answers import Refusal, Taken


def directive_routes(caller: Caller, sessions: Sessions, origin: str) -> APIRouter:
    """The page and its change, reading and sending through `caller`, for the person `sessions`
    holds. A change is taken only from `origin`, Change Manager's own."""
    directives = _Directives(caller, sessions, origin)
    routes = APIRouter()
    routes.add_api_route(DIRECTIVES_PATH, directives.shown, methods=["GET"])
    routes.add_api_route(CHANGE_PATH, directives.change, methods=["POST"])
    routes.add_api_route(f"{CHANGE_PATH}{AGAIN}", directives.change_again, methods=["POST"])
    return routes


class _Directives:
    def __init__(self, caller: Caller, sessions: Sessions, origin: str) -> None:
        self._caller = caller
        self._sessions = sessions
        self._origin = origin

    def shown(self, request: Request) -> Response:
        visit = visit_of(request, self._sessions, SESSION_COOKIE, directives_message)
        return not_signed_in(DIRECTIVES_PATH) if visit is None else self._shown(visit)

    def _shown(
        self,
        visit: Visit,
        boxes_on: Callable[[tuple[MemberParts, ...]], Boxes] = lambda _members: NOTHING_TYPED,
    ) -> Response:
        """The page, from a read of it now, with the text `boxes_on` puts in its forms."""
        read = self._caller.read_parts(CLIENTS_READS, visit.token)
        if read.given is not None:
            return directives_page(read.given, boxes_on(read.given))
        if read.refusal is None:
            return visit.says(503, text.COULDNT_READ, signed_in=True)
        if read.refusal is Refusal.LOGIN_REFUSED:
            return login_ended(self._sessions, visit, page_text.LOGIN_ENDED)
        return visit.says(409, page_text.READ_REFUSED, signed_in=True)

    async def change(self, request: Request) -> Response:
        given = await self._form_body(request)
        if isinstance(given, Response):
            return given
        visit, body = given
        posted = posted_change(body)
        if posted is None:
            return visit.says(400, page_text.NOT_A_FORM, signed_in=True)
        return await run_in_threadpool(self._changed, visit, posted)

    async def change_again(self, request: Request) -> Response:
        given = await self._form_body(request)
        if isinstance(given, Response):
            return given
        visit, body = given
        typed = limit_again(body)
        if typed is None:
            return visit.says(400, page_text.NOT_A_FORM, signed_in=True)
        return await run_in_threadpool(
            self._shown, visit, lambda members: limit_boxes(members, typed)
        )

    async def _form_body(self, request: Request) -> tuple[Visit, bytes] | Response:
        return await form_body(
            request,
            origin=self._origin,
            sessions=self._sessions,
            cookie=SESSION_COOKIE,
            says=directives_message,
            typed_in=limit_typed,
        )

    def _changed(self, visit: Visit, posted: PartChange) -> Response:
        """What's in force read again, and the change sent only when that shows the member."""
        read = self._caller.read_parts(CLIENTS_READS, visit.token)
        if read.given is None:
            if read.refusal is None:
                return visit.says(503, text.CANT_TELL, signed_in=True)
            return self._refused(read.refusal, visit)
        member = next((each for each in read.given if each.member == posted.member), None)
        if member is None:
            return visit.says(404, text.NO_SUCH_MEMBER, signed_in=True)
        if member.parts is None:
            return visit.says(503, text.CANT_TELL, signed_in=True)
        given = self._caller.change_part(visit.token, posted)
        if given.taken is Taken.STORED:
            return RedirectResponse(DIRECTIVES_PATH, 303, headers=PAGE_HEADERS)
        if given.refusal is None:
            return visit.says(503, text.CANT_TELL, signed_in=True)
        if given.refusal is Refusal.CHANGED_SINCE and posted.changes == 0 and posted.below:
            return visit.says(409, text.ALREADY_LISTED, signed_in=True)
        return self._refused(given.refusal, visit)

    def _refused(self, refusal: Refusal, visit: Visit) -> Response:
        """The page for a change that was refused."""
        if refusal is Refusal.LOGIN_REFUSED:
            return login_ended(self._sessions, visit, SENT_LOGIN_ENDED)
        kept = page_text.still_here(refusal)
        return visit.says(409, text.REFUSED[refusal], signed_in=True, still_here=kept)
