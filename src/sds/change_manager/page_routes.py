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
  or it's a 403 that reads nothing; the session, before the body, or a 401; the body, as an answer
  form (`answer_form`), or a 400, or a 413 over its cap; then the work is read again, and the answer
  is sent only when the posted fingerprint is the fingerprint of the version the work and number
  name (rule 31). Otherwise it's a 409 saying the version changed, and nothing is sent. The instance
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
- `POST /exposures/rotated`: the client's mark that an exposed credential SDS can't rotate is
  rotated (`exposure_pages`), through the answer's checks in the answer's order; then the notice by
  the posted name is read again, and the mark is sent only when it's an exposed credential, or it's
  a 404. Whether it may be marked is the instance's to judge. Stored is a 303 home.

Signed out, with no session or one that ended, a work's page, an onboarding's page, the answers, and
the acceptance are the same 401 page, whether the work exists or not, and read and send nothing. A
read, an answer, or an acceptance the instance refuses as `LOGIN_REFUSED` ends the session and
clears its cookie: the token expired, or the person isn't the client's login, and Change Manager
can't tell which. Of something sent, the page also says that nothing was recorded. Any other refusal
is its fixed text (`page_text.REFUSED`). A read that couldn't check is a 503, never an empty list or
a 404; an answer or an acceptance that couldn't check, or whose read again couldn't or found the
work unread, is a 503 saying that SDS can't tell whether it was recorded, since the person may have
sent it before, and it's never sent again. No page repeats the posted reason, the token, or the
session's id, and the routes log nothing: the caller logs each call's path, status, and answer.
"""

from typing import Any, Final

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from sds.change_manager import act_text
from sds.change_manager import page_text as text
from sds.change_manager.acceptance_form import PostedAcceptance, posted_acceptance
from sds.change_manager.act_forms import is_confirmed
from sds.change_manager.answer_form import Posted, posted_answer
from sds.change_manager.caller import Caller, ReadAnswer
from sds.change_manager.directive_pages import directives_link
from sds.change_manager.exposure_pages import (
    MARK_PATH,
    exposures_marked,
    exposures_waiting,
    posted_exposure,
)
from sds.change_manager.onboarding_pages import (
    onboarding_link,
    onboarding_page,
    onboardings_answered,
    onboardings_waiting,
    shown_onboarding_fingerprint,
)
from sds.change_manager.pages import (
    PAGE_HEADERS,
    link_to,
    message,
    signed_out_home,
    why_unread,
    work_page,
    works_page,
)
from sds.change_manager.posted_form import form_body
from sds.change_manager.reading import Exposure, UnreadWork, Version, Work
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import HOME_PATH, ONBOARDING_PATH, WORKS_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, clear_cookie
from sds.change_manager.version_shown import shown_fingerprint
from sds.identity_and_secrets.values import SecretValue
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
    routes.add_api_route(ACCEPTANCE, pages.acceptance, methods=["POST"])
    routes.add_api_route(CANCEL_THE_WORK, pages.cancel, methods=["POST"])
    routes.add_api_route(ONBOARDING_PAGE, pages.one_onboarding, methods=["GET"])
    routes.add_api_route(ONBOARDING_ANSWER, pages.onboarding_answer, methods=["POST"])
    routes.add_api_route(MARK_PATH, pages.mark_rotated, methods=["POST"])
    return routes


class _Pages:
    def __init__(self, caller: Caller, sessions: Sessions, origin: str) -> None:
        self._caller = caller
        self._sessions = sessions
        self._origin = origin

    def home(self, request: Request) -> Response:
        session_id = request.cookies.get(SESSION_COOKIE)
        token = self._sessions.token_of(session_id)
        if token is None:
            return signed_out_home()
        number = page_asked(request)
        if number is None:
            return message(400, text.NO_SUCH_PAGE, signed_in=True)
        read = self._caller.read_page(CLIENTS_READS, token, number)
        if read.given is None:
            return self._not_read(read, text.COULDNT_READ, session_id)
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
        session_id = request.cookies.get(SESSION_COOKIE)
        token = self._sessions.token_of(session_id)
        if token is None:
            return signed_out()
        name = request.path_params["work"]
        if link_to(name) is None:
            return message(404, text.NO_SUCH_WORK, signed_in=True)
        read = self._caller.read_work(CLIENTS_READS, token, name)
        if read.given is None:
            return self._not_read(read, text.COULDNT_READ, session_id, text.NO_SUCH_WORK)
        if isinstance(read.given, UnreadWork):
            said = f"{text.WORK_COULDNT_BE_READ} {why_unread(read.given)}"
            return message(503, said, signed_in=True)
        if isinstance(read.given, Exposure):
            return message(404, text.NO_SUCH_WORK, signed_in=True)
        return work_page(read.given)

    def one_onboarding(self, request: Request) -> Response:
        session_id = request.cookies.get(SESSION_COOKIE)
        token = self._sessions.token_of(session_id)
        if token is None:
            return signed_out()
        member = request.path_params["member"]
        if onboarding_link(member) is None:
            return message(404, text.NO_SUCH_ONBOARDING, signed_in=True)
        read = self._caller.read_onboarding(CLIENTS_READS, token, member)
        if read.given is None:
            return self._not_read(read, text.COULDNT_READ, session_id, text.NO_SUCH_ONBOARDING)
        return onboarding_page(read.given)

    async def onboarding_answer(self, request: Request) -> Response:
        given = await self._form_body(request)
        if isinstance(given, Response):
            return given
        token, session_id, body = given
        posted = posted_answer(body)
        if posted is None:
            return message(400, text.NOT_A_FORM, signed_in=True)
        member = request.path_params["member"]
        return await run_in_threadpool(self._onboarding_answered, token, session_id, member, posted)

    async def mark_rotated(self, request: Request) -> Response:
        given = await self._form_body(request)
        if isinstance(given, Response):
            return given
        token, session_id, body = given
        exposure = posted_exposure(body)
        if exposure is None:
            return message(400, text.NOT_A_FORM, signed_in=True)
        return await run_in_threadpool(self._marked, token, session_id, exposure)

    async def answer(self, request: Request) -> Response:
        given = await self._form_body(request)
        if isinstance(given, Response):
            return given
        token, session_id, body = given
        posted = posted_answer(body)
        if posted is None:
            return message(400, text.NOT_A_FORM, signed_in=True)
        work, number = request.path_params["work"], request.path_params["number"]
        return await run_in_threadpool(self._answered, token, session_id, work, number, posted)

    async def acceptance(self, request: Request) -> Response:
        given = await self._form_body(request)
        if isinstance(given, Response):
            return given
        token, session_id, body = given
        posted = posted_acceptance(body)
        if posted is None:
            return message(400, text.NOT_A_FORM, signed_in=True)
        work, posted_round = request.path_params["work"], request.path_params["round"]
        return await run_in_threadpool(
            self._accepted, token, session_id, work, posted_round, posted
        )

    async def cancel(self, request: Request) -> Response:
        given = await self._form_body(request)
        if isinstance(given, Response):
            return given
        token, session_id, body = given
        if not is_confirmed(body):
            return message(400, act_text.NOT_CONFIRMED, signed_in=True)
        work = request.path_params["work"]
        return await run_in_threadpool(self._cancelled, token, session_id, work)

    async def _form_body(
        self, request: Request
    ) -> tuple[SecretValue, str | None, bytes] | Response:
        return await form_body(
            request,
            origin=self._origin,
            sessions=self._sessions,
            cookie=SESSION_COOKIE,
            says=message,
        )

    def _answered(
        self, token: SecretValue, session_id: str | None, work: str, number: str, posted: Posted
    ) -> Response:
        """The work read again, and the answer sent only to the version it names, when the posted
        fingerprint is that version's."""
        named = self._work_again(token, session_id, work, text.NO_SUCH_VERSION)
        if isinstance(named, Response):
            return named
        version = _version_of(named, number)
        if version is None:
            return message(404, text.NO_SUCH_VERSION, signed_in=True)
        if posted.fingerprint != shown_fingerprint(version):
            return message(409, text.VERSION_CHANGED, signed_in=True)
        given = self._caller.answer(token, version, posted.choice, posted.reason)
        return self._sent(given, link_to(work), session_id)

    def _onboarding_answered(
        self, token: SecretValue, session_id: str | None, member: str, posted: Posted
    ) -> Response:
        """The onboarding read again, and the answer sent only to the one the read gives for
        `member`, when the posted fingerprint is that onboarding's."""
        if onboarding_link(member) is None:
            return message(404, text.NO_SUCH_ONBOARDING, signed_in=True)
        read = self._caller.read_onboarding(CLIENTS_READS, token, member)
        onboarding = read.given
        if onboarding is None:
            return self._not_read_again(read, text.CANT_TELL, session_id, text.NO_SUCH_ONBOARDING)
        if posted.fingerprint != shown_onboarding_fingerprint(onboarding):
            return message(409, text.ONBOARDING_CHANGED, signed_in=True)
        given = self._caller.answer_onboarding(token, onboarding, posted.choice, posted.reason)
        return self._sent(given, onboarding_link(member), session_id)

    def _marked(self, token: SecretValue, session_id: str | None, work: str) -> Response:
        """The notice read again, and the mark sent only when it's an exposed credential's."""
        exposure = self._read_again(token, session_id, work, text.NO_SUCH_EXPOSURE)
        if isinstance(exposure, Response):
            return exposure
        if not isinstance(exposure, Exposure):
            return message(404, text.NO_SUCH_EXPOSURE, signed_in=True)
        return self._sent(self._caller.mark_rotated(token, exposure), HOME_PATH, session_id)

    def _accepted(
        self,
        token: SecretValue,
        session_id: str | None,
        work: str,
        posted_round: str,
        posted: PostedAcceptance,
    ) -> Response:
        """The work read again, and the acceptance sent only when the posted round is the one the
        work stands in. Whether the client may accept it is the instance's to judge."""
        named = self._work_again(token, session_id, work, text.NO_SUCH_WORK)
        if isinstance(named, Response):
            return named
        if named.place is None or posted_round != str(named.place.round):
            return message(409, text.MOVED_ON, signed_in=True)
        given = self._caller.accept(
            token, named, named.place.round, posted.acceptance, posted.reason
        )
        return self._sent(given, link_to(work), session_id)

    def _cancelled(self, token: SecretValue, session_id: str | None, work: str) -> Response:
        """The work read again, and the cancel sent. Whether the client may cancel it is the
        instance's to judge."""
        named = self._work_again(token, session_id, work, text.NO_SUCH_WORK, act_text.COULDNT_CHECK)
        if isinstance(named, Response):
            return named
        if named.place is None:
            return message(409, text.MOVED_ON, signed_in=True)
        given = self._caller.act(token, CANCEL, named)
        if given.refusal is Refusal.CANT_CANCEL:
            return message(409, act_text.CANT_ACT[Refusal.CANT_CANCEL], signed_in=True)
        if given.taken is Taken.COULDNT_CHECK:
            return message(503, act_text.COULDNT_CHECK, signed_in=True)
        return self._sent(given, link_to(work), session_id)

    def _work_again(
        self,
        token: SecretValue,
        session_id: str | None,
        work: str,
        none_such: str,
        cant_tell: str = text.CANT_TELL,
    ) -> Work | Response:
        """The work an answer or an acceptance names, read again before anything is sent; or, for a
        name with no work or no page, a 404 saying `none_such`; or `_read_again`'s page."""
        if link_to(work) is None:
            return message(404, none_such, signed_in=True)
        named = self._read_again(token, session_id, work, none_such, cant_tell)
        if isinstance(named, Exposure):
            return message(404, none_such, signed_in=True)
        return named

    def _read_again(
        self,
        token: SecretValue,
        session_id: str | None,
        work: str,
        none_such: str,
        cant_tell: str = text.CANT_TELL,
    ) -> Work | Exposure | Response:
        """What the record holds by the name `work`, read again before anything is sent; or a 503
        saying `cant_tell`, when it couldn't be read; or the refusal's page."""
        read = self._caller.read_work(CLIENTS_READS, token, work)
        if read.given is None:
            return self._not_read_again(read, cant_tell, session_id, none_such)
        if isinstance(read.given, UnreadWork):
            return message(503, cant_tell, signed_in=True)
        return read.given

    def _sent(self, given: IntakeAnswer, back: str | None, session_id: str | None) -> Response:
        """Stored is a 303 to `back`, the page answered from, or home; refused is its page;
        couldn't check is a 503 saying SDS can't tell whether it was recorded."""
        if given.taken is Taken.STORED:
            return RedirectResponse(back or HOME_PATH, 303, headers=PAGE_HEADERS)
        if given.taken is Taken.REFUSED:
            return self._refused(given.refusal, session_id, SENT_LOGIN_ENDED)
        return message(503, text.CANT_TELL, signed_in=True)

    def _not_read(
        self,
        read: ReadAnswer[Any],
        couldnt_check: str,
        session_id: str | None,
        none_such: str = text.NO_SUCH_WORK,
        ended: str = text.LOGIN_ENDED,
    ) -> Response:
        """The page for a read that gave nothing: a 404 saying `none_such` when the instance has
        nothing by the name, another refusal's page, or a 503 saying `couldnt_check`. `ended` is
        what it says when the login was refused."""
        if read.taken is not Taken.REFUSED:
            return message(503, couldnt_check, signed_in=True)
        if read.refusal in NONE_BY_THE_NAME:
            return message(404, none_such, signed_in=True)
        return self._refused(read.refusal, session_id, ended)

    def _not_read_again(
        self, read: ReadAnswer[Any], cant_tell: str, session_id: str | None, none_such: str
    ) -> Response:
        """`_not_read`'s page, for the read before something the person sent goes on."""
        return self._not_read(read, cant_tell, session_id, none_such, SENT_LOGIN_ENDED)

    def _refused(self, refusal: Refusal | None, session_id: str | None, ended: str) -> Response:
        """The page for a refusal: a refused login ends the session and clears its cookie. A
        refused answer always names its refusal; none would get the fixed text the rest get."""
        if refusal is Refusal.LOGIN_REFUSED:
            return login_ended(self._sessions, session_id, ended)
        status, said = (
            text.REFUSED[refusal] if refusal is not None else (409, text.REFUSED_OTHERWISE)
        )
        return message(status, said, signed_in=True)


def login_ended(sessions: Sessions, session_id: str | None, said: str) -> Response:
    """The page for a login the instance refused, which ends the session and clears its cookie, and
    says `said`."""
    sessions.end(session_id)
    response = message(403, said, signed_in=False)
    clear_cookie(response, SESSION_COOKIE)
    return response


def signed_out() -> Response:
    return message(401, text.NOT_SIGNED_IN, signed_in=False)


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
