"""Change Manager's pages: the client's works and onboardings, one work's page, the answer to a
proposal version, the client's acceptance of a round, their cancel of a work, and an onboarding's
page and its answer (HQ decisions D-106, D-109, D-129, D-132, and D-174; rules 8, 10, 23, 30, and
31).

Each route reads only what it shows or answers: the list a page of the works, and every other route
the one work, exposed credential, or onboarding it names, and no other.

- `GET /`: signed out, a page with a link to sign in. Signed in, what waits
  for the person comes first: every work, each onboarding, linked to its page, and each exposed
  credential SDS can't rotate, with the form to mark it rotated. Then a link to the client's
  directives and version limits (`directive_routes`, which has their page), the onboardings and
  exposed credentials with their answer, and a page of the works, newest first, each linked to its
  page, and each work met that the instance couldn't read. `?page=<number>` says which page, the
  first when it says none. A page that isn't a whole number from 1 is a 400 page that reads nothing,
  and one past the last is a 404 page.
- `GET /works/{work}`: one work's page, from a read of that work. A name the client has no work by
  is a 404 page, and a work the instance couldn't read is a 503 page that says so.
- `POST /works/{work}/versions/{number}/answer`: approve or refuse, with a reason or none. In this
  order: the request's `Origin` must be Change Manager's own (`sign_in_parts.from_its_own_origin`),
  or it's a 403 that reads nothing; the session, or a 401, which reads the body only to hold the
  reason that was typed (`posted_form`); the body, as an answer form (`answer_form`), or a 400, or a
  413 over its cap; then the work is read again, and the answer is sent only when the posted
  fingerprint is the fingerprint of the version the work and number name (rule 31). Otherwise it's
  a 409 saying the version changed, and nothing is sent. The instance
  checks the fingerprint again; its refusal is the authority. Stored is a 303 to the work's page.
  The read and the answer block, so they run on Starlette's threads.
- `POST /works/{work}/rounds/{round}/acceptance`: accept, or don't accept with a reason or none, as
  an acceptance form (`acceptance_form`). In the answer's order, through the same checks of the
  origin, the session, the form's type, and its cap; then the work is read again, which the client
  must have (or a 404), and the acceptance is sent only when the posted round, written as the read
  writes it, is the round the work stands in. Otherwise, or with no place, it's a 409 saying the
  work moved on, and nothing is sent. Whether the client may accept is the instance's to judge, so
  the route doesn't hold back on what the read says: a second submit is sent too, and the instance
  answers the same answer stored, adding nothing.
- `POST /works/{work}/cancel`: cancel the work, with the box that confirms it ticked (`act_forms`),
  through the answer's checks in the answer's order; then the work is read again, and the cancel is
  sent. Whether the client may cancel it is the instance's to judge. Stored is a 303 to the work's
  page. One that couldn't check says so, and that the work's page shows what happened, and so does
  a read before it that couldn't.
- `GET /onboarding/{member}`: the onboarding proposed for the member, from a read of it
  (`onboarding_pages`, D-174). A member with no onboarding is a 404 page.
- `POST /onboarding/{member}/answer`: approve or refuse it, with a reason or none, as an answer
  form, through the answer's checks in the answer's order; then the onboarding is read again, and
  the answer is sent only when the posted fingerprint is the fingerprint of the onboarding the read
  gives for that member (rule 31). Otherwise it's a 409 saying the onboarding changed, and nothing
  is sent; with none, a 404. Stored is a 303 to the onboarding's page.
- `POST` at an answer's path or an acceptance's, and `/again`: back to the form with the reason that
  was typed in it (`typed_text`), after a page said that the form wasn't taken. Through the same
  checks in the same order, with the reason as the form's one field; then it's the work's page, or
  the onboarding's, read afresh, with the reason in the form's box. It sends the instance only that
  read: the person answers on the page it gives.
- `POST /exposures/rotated`: the client's mark that an exposed credential SDS can't rotate is
  rotated (`exposure_pages`), through the answer's checks in the answer's order; then the notice by
  the posted name is read again, and the mark is sent only when it's an exposed credential, or it's
  a 404. Whether it may be marked is the instance's to judge. Stored is a 303 home.

Signed out, with no session or one that ended, a work's page, an onboarding's page, the answers, and
the acceptance are the same 401 page, whether the work exists or not, and read and send nothing. Its
link to sign in returns to the page the person was on. A read, an answer, or an acceptance the
instance refuses as `LOGIN_REFUSED` ends the session and clears its cookie: the token expired, or
the person isn't the client's login, and Change Manager can't tell which. Of something sent, the
page also says that nothing was recorded. Any other refusal of something sent is its fixed text
(`page_text.REFUSED`), and of a page only opened, that SDS refused to show it. A read that couldn't
check is a 503, never an empty list or a 404; an answer or an acceptance that couldn't check, or
whose read again couldn't or found the work unread, is a 503 saying that SDS can't tell whether it
was recorded, since the person may have sent it before, and it's never sent again. A page that says
an answer or an acceptance wasn't taken holds the reason the person typed, for them alone, once it
was read; it's in no address, cookie, header, or log. No page repeats the token or the session's id,
and the routes log nothing: the caller logs each call's path, status, and answer.
"""

from collections.abc import Callable
from functools import partial
from typing import Any, Final
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from sds.change_manager import act_text
from sds.change_manager import page_text as text
from sds.change_manager.acceptance_form import FIELDS as ACCEPTANCE_FIELDS
from sds.change_manager.acceptance_form import PostedAcceptance, posted_acceptance
from sds.change_manager.act_forms import is_confirmed
from sds.change_manager.answer_form import FIELDS as ANSWER_FIELDS
from sds.change_manager.answer_form import REASON, Posted, fields_of, posted_answer
from sds.change_manager.caller import Caller, ReadAnswer
from sds.change_manager.directive_pages import directives_link
from sds.change_manager.exposure_pages import (
    MARK_PATH,
    exposures_marked,
    exposures_waiting,
    posted_exposure,
)
from sds.change_manager.onboarding_pages import (
    ANSWER_BOX,
    onboarding_answer_path,
    onboarding_link,
    onboarding_page,
    onboardings_answered,
    onboardings_waiting,
    shown_onboarding_fingerprint,
)
from sds.change_manager.own_pages import link_to
from sds.change_manager.pages import (
    PAGE_HEADERS,
    acceptance_box,
    acceptance_path,
    answer_box,
    answer_path,
    message,
    signed_out_home,
    why_unread,
    work_page,
    works_page,
)
from sds.change_manager.posted_form import Visit, form_body, visit_of
from sds.change_manager.reading import Exposure, UnreadWork, Version, Work
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import HOME_PATH, ONBOARDING_PATH, WORKS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, clear_cookie
from sds.change_manager.typed_text import AGAIN, NOTHING_TYPED, Boxes, Typed, reason_typed
from sds.change_manager.version_shown import shown_fingerprint
from sds.instance.web.wire import CANCEL, CLIENTS_READS, PAGE, page_number
from sds.intake.answers import IntakeAnswer, Refusal, Taken

WORK_PAGE: Final = f"{WORKS_PATH}/{{work:path}}"
ANSWER: Final = f"{WORK_PAGE}/versions/{{number}}/answer"
ACCEPTANCE: Final = f"{WORK_PAGE}/rounds/{{round}}/acceptance"
CANCEL_THE_WORK: Final = f"{WORK_PAGE}/{CANCEL}"
ONBOARDING_PAGE: Final = f"{ONBOARDING_PATH}/{{member:path}}"
ONBOARDING_ANSWER: Final = f"{ONBOARDING_PAGE}/answer"
# A read's refusals that say the instance has nothing by the name asked for.
NONE_BY_THE_NAME: Final = frozenset({Refusal.NO_SUCH_WORK, Refusal.NO_ONBOARDING})
# What the page says when the login was refused for something the person sent.
SENT_LOGIN_ENDED: Final = f"{text.LOGIN_ENDED} {text.NOTHING_RECORDED}"


def page_routes(caller: Caller, sessions: Sessions, origin: str) -> APIRouter:
    """The pages, reading and answering through `caller`, for the person `sessions` holds. The
    answer is taken only from `origin`, Change Manager's own."""
    pages = _Pages(caller, sessions, origin)
    routes = APIRouter()
    routes.add_api_route(HOME_PATH, pages.home, methods=["GET"])
    routes.add_api_route(WORK_PAGE, pages.one_work, methods=["GET"])
    routes.add_api_route(ANSWER, pages.answer, methods=["POST"])
    routes.add_api_route(f"{ANSWER}{AGAIN}", pages.answer_again, methods=["POST"])
    routes.add_api_route(ACCEPTANCE, pages.acceptance, methods=["POST"])
    routes.add_api_route(f"{ACCEPTANCE}{AGAIN}", pages.acceptance_again, methods=["POST"])
    routes.add_api_route(CANCEL_THE_WORK, pages.cancel, methods=["POST"])
    routes.add_api_route(ONBOARDING_PAGE, pages.one_onboarding, methods=["GET"])
    routes.add_api_route(ONBOARDING_ANSWER, pages.onboarding_answer, methods=["POST"])
    routes.add_api_route(f"{ONBOARDING_ANSWER}{AGAIN}", pages.onboarding_again, methods=["POST"])
    routes.add_api_route(MARK_PATH, pages.mark_rotated, methods=["POST"])
    return routes


class _Pages:
    def __init__(self, caller: Caller, sessions: Sessions, origin: str) -> None:
        self._caller = caller
        self._sessions = sessions
        self._origin = origin

    def home(self, request: Request) -> Response:
        visit = self._visit(request, HOME_PATH)
        if visit is None:
            return signed_out_home()
        number = page_asked(request)
        if number is None:
            return message(400, text.NO_SUCH_PAGE, signed_in=True)
        read = self._caller.read_page(CLIENTS_READS, visit.token, number)
        if read.given is None:
            return self._not_read(read, visit)
        if number > read.given.pages:
            return message(404, text.NO_SUCH_PAGE, signed_in=True)
        exposures, onboardings = read.given.exposures, read.given.onboardings
        return works_page(
            read.given,
            waiting_too=onboardings_waiting(onboardings) + exposures_waiting(exposures),
            beside=directives_link()
            + onboardings_answered(onboardings)
            + exposures_marked(exposures),
        )

    def one_work(self, request: Request) -> Response:
        name = request.path_params["work"]
        visit = self._visit(request, link_to(name))
        return not_signed_in(link_to(name)) if visit is None else self._work_shown(visit, name)

    def _work_shown(self, visit: Visit, name: str, boxes: Boxes = NOTHING_TYPED) -> Response:
        """The work's page, from a read of it now, with `boxes` in its forms."""
        if link_to(name) is None:
            return visit.says(404, text.NO_SUCH_WORK, signed_in=True)
        read = self._caller.read_work(CLIENTS_READS, visit.token, name)
        if read.given is None:
            return self._not_read(read, visit, text.NO_SUCH_WORK)
        if isinstance(read.given, UnreadWork):
            said = f"{text.WORK_COULDNT_BE_READ} {why_unread(read.given)}"
            return visit.says(503, said, signed_in=True)
        if isinstance(read.given, Exposure):
            return visit.says(404, text.NO_SUCH_WORK, signed_in=True)
        return work_page(read.given, boxes)

    def one_onboarding(self, request: Request) -> Response:
        member = request.path_params["member"]
        link = onboarding_link(member)
        visit = self._visit(request, link)
        return not_signed_in(link) if visit is None else self._onboarding_shown(visit, member)

    def _onboarding_shown(
        self, visit: Visit, member: str, boxes: Boxes = NOTHING_TYPED
    ) -> Response:
        """The onboarding's page, from a read of it now, with `boxes` in its form."""
        if onboarding_link(member) is None:
            return visit.says(404, text.NO_SUCH_ONBOARDING, signed_in=True)
        read = self._caller.read_onboarding(CLIENTS_READS, visit.token, member)
        if read.given is None:
            return self._not_read(read, visit, text.NO_SUCH_ONBOARDING)
        return onboarding_page(read.given, boxes)

    async def onboarding_answer(self, request: Request) -> Response:
        member = request.path_params["member"]
        given = await self._onboardings_form(request)
        if isinstance(given, Response):
            return given
        visit, body = given
        posted = posted_answer(body)
        if posted is None:
            return visit.says(400, text.NOT_A_FORM, signed_in=True)
        return await run_in_threadpool(self._onboarding_answered, visit, member, posted)

    async def onboarding_again(self, request: Request) -> Response:
        member = request.path_params["member"]
        shows = partial(self._onboarding_shown, member=member)
        return await _again(await self._onboardings_form(request), shows, ANSWER_BOX)

    async def _onboardings_form(self, request: Request) -> tuple[Visit, bytes] | Response:
        link = onboarding_link(request.path_params["member"])
        action = None if link is None else onboarding_answer_path(link)
        return await self._form_body(request, link, _reason_in(ANSWER_FIELDS, action))

    async def mark_rotated(self, request: Request) -> Response:
        given = await self._form_body(request, HOME_PATH)
        if isinstance(given, Response):
            return given
        visit, body = given
        exposure = posted_exposure(body)
        if exposure is None:
            return message(400, text.NOT_A_FORM, signed_in=True)
        return await run_in_threadpool(self._marked, visit, exposure)

    async def answer(self, request: Request) -> Response:
        given = await self._answers_form(request)
        if isinstance(given, Response):
            return given
        visit, body = given
        posted = posted_answer(body)
        if posted is None:
            return visit.says(400, text.NOT_A_FORM, signed_in=True)
        work, number = request.path_params["work"], request.path_params["number"]
        return await run_in_threadpool(self._answered, visit, work, number, posted)

    async def answer_again(self, request: Request) -> Response:
        work, number = request.path_params["work"], request.path_params["number"]
        shows = partial(self._work_shown, name=work)
        return await _again(await self._answers_form(request), shows, answer_box(number))

    async def _answers_form(self, request: Request) -> tuple[Visit, bytes] | Response:
        link, number = link_to(request.path_params["work"]), request.path_params["number"]
        action = None if link is None else answer_path(link, quote(number, safe=""))
        return await self._form_body(request, link, _reason_in(ANSWER_FIELDS, action))

    async def acceptance(self, request: Request) -> Response:
        given = await self._acceptances_form(request)
        if isinstance(given, Response):
            return given
        visit, body = given
        posted = posted_acceptance(body)
        if posted is None:
            return visit.says(400, text.NOT_A_FORM, signed_in=True)
        work, posted_round = request.path_params["work"], request.path_params["round"]
        return await run_in_threadpool(self._accepted, visit, work, posted_round, posted)

    async def acceptance_again(self, request: Request) -> Response:
        shows = partial(self._work_shown, name=request.path_params["work"])
        box = acceptance_box(request.path_params["round"])
        return await _again(await self._acceptances_form(request), shows, box)

    async def _acceptances_form(self, request: Request) -> tuple[Visit, bytes] | Response:
        link, round = link_to(request.path_params["work"]), request.path_params["round"]
        action = None if link is None else acceptance_path(link, quote(round, safe=""))
        return await self._form_body(request, link, _reason_in(ACCEPTANCE_FIELDS, action))

    async def cancel(self, request: Request) -> Response:
        work = request.path_params["work"]
        given = await self._form_body(request, link_to(work))
        if isinstance(given, Response):
            return given
        visit, body = given
        if not is_confirmed(body):
            return message(400, act_text.NOT_CONFIRMED, signed_in=True)
        return await run_in_threadpool(self._cancelled, visit, work)

    def _visit(self, request: Request, link: str | None) -> Visit | None:
        """The visit of the person signed in to the page at `link`, or None."""
        return visit_of(request, self._sessions, SESSION_COOKIE, partial(message, back=link))

    async def _form_body(
        self,
        request: Request,
        link: str | None,
        typed_in: Callable[[bytes], Typed | None] | None = None,
    ) -> tuple[Visit, bytes] | Response:
        """`form_body` of a form on the page at `link`."""
        return await form_body(
            request,
            origin=self._origin,
            sessions=self._sessions,
            cookie=SESSION_COOKIE,
            says=partial(message, back=link),
            typed_in=typed_in,
        )

    def _answered(self, visit: Visit, work: str, number: str, posted: Posted) -> Response:
        """The work read again, and the answer sent only to the version it names, when the posted
        fingerprint is that version's."""
        named = self._work_again(visit, work, text.NO_SUCH_VERSION)
        if isinstance(named, Response):
            return named
        version = _version_of(named, number)
        if version is None:
            return visit.says(404, text.NO_SUCH_VERSION, signed_in=True)
        if posted.fingerprint != shown_fingerprint(version):
            return visit.says(409, text.VERSION_CHANGED, signed_in=True)
        given = self._caller.answer(visit.token, version, posted.choice, posted.reason)
        return self._sent(given, link_to(work), visit)

    def _onboarding_answered(self, visit: Visit, member: str, posted: Posted) -> Response:
        """The onboarding read again, and the answer sent only to the one the read gives for
        `member`, when the posted fingerprint is that onboarding's."""
        if onboarding_link(member) is None:
            return visit.says(404, text.NO_SUCH_ONBOARDING, signed_in=True)
        read = self._caller.read_onboarding(CLIENTS_READS, visit.token, member)
        onboarding = read.given
        if onboarding is None:
            return self._not_read_again(read, visit, text.CANT_TELL, text.NO_SUCH_ONBOARDING)
        if posted.fingerprint != shown_onboarding_fingerprint(onboarding):
            return visit.says(409, text.ONBOARDING_CHANGED, signed_in=True)
        given = self._caller.answer_onboarding(
            visit.token, onboarding, posted.choice, posted.reason
        )
        return self._sent(given, onboarding_link(member), visit)

    def _marked(self, visit: Visit, work: str) -> Response:
        """The notice read again, and the mark sent only when it's an exposed credential's."""
        exposure = self._read_again(visit, work, text.NO_SUCH_EXPOSURE)
        if isinstance(exposure, Response):
            return exposure
        if not isinstance(exposure, Exposure):
            return visit.says(404, text.NO_SUCH_EXPOSURE, signed_in=True)
        return self._sent(self._caller.mark_rotated(visit.token, exposure), HOME_PATH, visit)

    def _accepted(
        self,
        visit: Visit,
        work: str,
        posted_round: str,
        posted: PostedAcceptance,
    ) -> Response:
        """The work read again, and the acceptance sent only when the posted round is the one the
        work stands in. Whether the client may accept it is the instance's to judge."""
        named = self._work_again(visit, work, text.NO_SUCH_WORK)
        if isinstance(named, Response):
            return named
        if named.place is None or posted_round != str(named.place.round):
            return visit.says(409, text.MOVED_ON, signed_in=True)
        given = self._caller.accept(
            visit.token, named, named.place.round, posted.acceptance, posted.reason
        )
        return self._sent(given, link_to(work), visit)

    def _cancelled(self, visit: Visit, work: str) -> Response:
        """The work read again, and the cancel sent. Whether the client may cancel it is the
        instance's to judge."""
        named = self._work_again(visit, work, text.NO_SUCH_WORK, act_text.COULDNT_CHECK)
        if isinstance(named, Response):
            return named
        if named.place is None:
            return visit.says(409, text.MOVED_ON, signed_in=True)
        given = self._caller.act(visit.token, CANCEL, named)
        if given.refusal is Refusal.CANT_CANCEL:
            return visit.says(409, act_text.CANT_ACT[Refusal.CANT_CANCEL], signed_in=True)
        if given.taken is Taken.COULDNT_CHECK:
            return visit.says(503, act_text.COULDNT_CHECK, signed_in=True)
        return self._sent(given, link_to(work), visit)

    def _work_again(
        self,
        visit: Visit,
        work: str,
        none_such: str,
        cant_tell: str = text.CANT_TELL,
    ) -> Work | Response:
        """The work an answer or an acceptance names, read again before anything is sent; or, for a
        name with no work or no page, a 404 saying `none_such`; or `_read_again`'s page."""
        if link_to(work) is None:
            return visit.says(404, none_such, signed_in=True)
        named = self._read_again(visit, work, none_such, cant_tell)
        if isinstance(named, Exposure):
            return visit.says(404, none_such, signed_in=True)
        return named

    def _read_again(
        self,
        visit: Visit,
        work: str,
        none_such: str,
        cant_tell: str = text.CANT_TELL,
    ) -> Work | Exposure | Response:
        """What the record holds by the name `work`, read again before anything is sent; or a 503
        saying `cant_tell`, when it couldn't be read; or the refusal's page."""
        read = self._caller.read_work(CLIENTS_READS, visit.token, work)
        if read.given is None:
            return self._not_read_again(read, visit, cant_tell, none_such)
        if isinstance(read.given, UnreadWork):
            return visit.says(503, cant_tell, signed_in=True)
        return read.given

    def _sent(self, given: IntakeAnswer, back: str | None, visit: Visit) -> Response:
        """Stored is a 303 to `back`, the page answered from, or home; refused is its page;
        couldn't check is a 503 saying SDS can't tell whether it was recorded."""
        if given.taken is Taken.STORED:
            return RedirectResponse(back or HOME_PATH, 303, headers=PAGE_HEADERS)
        if given.taken is Taken.REFUSED:
            return self._refused(given.refusal, visit)
        return visit.says(503, text.CANT_TELL, signed_in=True)

    def _not_read(
        self, read: ReadAnswer[Any], visit: Visit, none_such: str = text.NO_SUCH_WORK
    ) -> Response:
        """The page for one the person opened, whose read gave nothing: a 404 saying `none_such`
        when the instance has nothing by the name, that the login ended or SDS refused to show it,
        or a 503."""
        if read.taken is not Taken.REFUSED:
            return visit.says(503, text.COULDNT_READ, signed_in=True)
        if read.refusal in NONE_BY_THE_NAME:
            return visit.says(404, none_such, signed_in=True)
        if read.refusal is Refusal.LOGIN_REFUSED:
            return login_ended(self._sessions, visit, text.LOGIN_ENDED)
        return visit.says(409, text.READ_REFUSED, signed_in=True)

    def _not_read_again(
        self, read: ReadAnswer[Any], visit: Visit, cant_tell: str, none_such: str
    ) -> Response:
        """The page for the read before something the person sent goes on, which gave nothing: a 404
        saying `none_such`, the refusal's page, or a 503 saying `cant_tell`."""
        if read.taken is not Taken.REFUSED:
            return visit.says(503, cant_tell, signed_in=True)
        if read.refusal in NONE_BY_THE_NAME:
            return visit.says(404, none_such, signed_in=True)
        return self._refused(read.refusal, visit)

    def _refused(self, refusal: Refusal | None, visit: Visit) -> Response:
        """The page for something sent that was refused: a refused login ends the session and clears
        its cookie. A refused answer always names its refusal; none would get the fixed text the
        rest get."""
        if refusal is Refusal.LOGIN_REFUSED:
            return login_ended(self._sessions, visit, SENT_LOGIN_ENDED)
        status, said = (
            text.REFUSED[refusal] if refusal is not None else (409, text.REFUSED_OTHERWISE)
        )
        return visit.says(status, said, signed_in=True, still_here=text.still_here(refusal))


def _reason_in(
    fields: frozenset[str], action: str | None
) -> Callable[[bytes], Typed | None] | None:
    """Gives the reason typed in a body of the form posted to `action`; None for a form that has no
    address, since its page has no link."""
    return None if action is None else partial(reason_typed, fields=fields, action=action)


async def _again(
    given: tuple[Visit, bytes] | Response, shows: Callable[..., Response], box: str
) -> Response:
    """The page `shows` makes now, with the posted reason in `box`; or the page that refuses the
    form."""
    if isinstance(given, Response):
        return given
    visit, body = given
    posted = fields_of(body, frozenset({REASON}))
    if not posted:
        return visit.says(400, text.NOT_A_FORM, signed_in=True)
    return await run_in_threadpool(shows, visit, boxes={box: posted[REASON]})


def login_ended(sessions: Sessions, visit: Visit, said: str) -> Response:
    """The page for a login the instance refused, which ends the session and clears its cookie, and
    says `said`."""
    sessions.end(visit.session_id)
    response = visit.says(403, said, signed_in=False)
    clear_cookie(response, SESSION_COOKIE)
    return response


def not_signed_in(link: str | None) -> Response:
    """The 401 of the page at `link`, whose sign-in returns there."""
    return message(401, text.NOT_SIGNED_IN, signed_in=False, back=link)


def page_asked(request: Request) -> int | None:
    """The page the browser asks for: the first when it names none, and None for one that isn't a
    whole number from 1."""
    given = request.query_params.getlist(PAGE)
    return page_number(given) if given else 1


def _version_of(work: Work, number: str) -> Version | None:
    """The work's version with `number`, written as a whole number in ASCII digits."""
    if not (number.isascii() and number.isdigit()):
        return None
    return next((version for version in work.versions if version.number == int(number)), None)
