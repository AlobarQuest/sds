"""Change Manager's pages: the client's works and onboardings, one work's page, the answer to a
proposal version, the client's acceptance of a round, and an onboarding's page and its answer (HQ
decisions D-106, D-129, D-132, and D-174; rules 10, 23, 30, and 31).

- `GET /`: signed out, a page with a link to sign in. Signed in, each exposed credential SDS can't
  rotate the read gives, with the form to mark it rotated, each onboarding, linked to its page,
  then every work, each linked to its page, and each work the instance couldn't
  read.
- `GET /works/{work}`: one work's page, from the same read. A name the read doesn't hold is a 404
  page.
- `POST /works/{work}/versions/{number}/answer`: approve or refuse, with a reason or none. In this
  order: the request's `Origin` must be Change Manager's own (`sign_in_parts.from_its_own_origin`),
  or it's a 403 that reads nothing; the session, before the body, or a 401; the body, as an answer
  form (`answer_form`), or a 400, or a 413 over its cap; then the record is read again, and the
  answer is sent only when the posted fingerprint is the fingerprint of the version the work and
  number name (rule 31). Otherwise it's a 409 saying the version changed, and nothing is sent. The
  instance checks the fingerprint again; its refusal is the authority. Stored is a 303 to the
  work's page. The read and the answer block, so they run on Starlette's threads.
- `POST /works/{work}/rounds/{round}/acceptance`: accept, or don't accept with a reason or none, as
  an acceptance form (`acceptance_form`). In the answer's order, through the same checks of the
  origin, the session, the form's type, and its cap; then the record is read again, the work named
  must be in it (or a 404), and the acceptance is sent only when the posted round, written as the
  read writes it, is the round the work stands in. Otherwise, or with no place, it's a 409 saying
  the work moved on, and nothing is sent. Whether the client may accept is the instance's to judge,
  so the route doesn't hold back on what the read says: a second submit is sent too, and the
  instance answers the same answer stored, adding nothing.
- `GET /onboarding/{member}`: the onboarding proposed for the member, from the same read
  (`onboarding_pages`, D-174). A member the read holds no onboarding for is a 404 page.
- `POST /onboarding/{member}/answer`: approve or refuse it, with a reason or none, as an answer
  form, through the answer's checks in the answer's order; then the record is read again, and the
  answer is sent only when the posted fingerprint is the fingerprint of the onboarding the read
  gives for that member (rule 31). Otherwise it's a 409 saying the onboarding changed, and nothing
  is sent; with none, a 404. Stored is a 303 to the onboarding's page.
- `POST /exposures/rotated`: the client's mark that an exposed credential SDS can't rotate is
  rotated (`exposure_pages`), through the answer's checks in the answer's order; then the record is
  read again, and the mark is sent only for an exposed credential the read gives by the posted
  name, or it's a 404. Whether it may be marked is the instance's to judge. Stored is a 303 home.

Signed out, with no session or one that ended, a work's page, an onboarding's page, the answers, and
the acceptance are the same 401 page, whether the work exists or not, and read and send nothing. A
read, an answer, or an acceptance the instance refuses as `LOGIN_REFUSED` ends the session and
clears its cookie: the token expired, or the person isn't the client's login, and Change Manager
can't tell which. Any other refusal is its fixed text (`page_text.REFUSED`). A read that couldn't
check is a 503, never an empty list or a 404; an answer or an acceptance that couldn't check, or
whose read again couldn't, is a 503 saying it wasn't recorded, and it's never sent again. No page
repeats the posted reason, the token, or the session's id, and the routes log nothing: the caller
logs each call's path, status, and answer.
"""

from typing import Final

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from sds.change_manager import page_text as text
from sds.change_manager.acceptance_form import PostedAcceptance, posted_acceptance
from sds.change_manager.answer_form import Posted, body_under_the_cap, is_a_form, posted_answer
from sds.change_manager.caller import Caller, Onboarding, ReadAnswer
from sds.change_manager.exposure_pages import MARK_PATH, exposures_list, posted_exposure
from sds.change_manager.onboarding_pages import (
    onboarding_link,
    onboarding_page,
    onboardings_list,
    shown_onboarding_fingerprint,
)
from sds.change_manager.pages import (
    PAGE_HEADERS,
    link_to,
    message,
    shown_fingerprint,
    signed_out_home,
    work_page,
    works_page,
)
from sds.change_manager.reading import Version, Work
from sds.change_manager.sessions import Sessions
from sds.change_manager.sign_in_parts import (
    HOME_PATH,
    ONBOARDING_PATH,
    WORKS_PATH,
    from_its_own_origin,
)
from sds.change_manager.sign_in_routes import SESSION_COOKIE, clear_cookie
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import IntakeAnswer, Refusal, Taken

WORK_PAGE: Final = f"{WORKS_PATH}/{{work:path}}"
ANSWER: Final = f"{WORK_PAGE}/versions/{{number}}/answer"
ACCEPTANCE: Final = f"{WORK_PAGE}/rounds/{{round}}/acceptance"
ONBOARDING_PAGE: Final = f"{ONBOARDING_PATH}/{{member:path}}"
ONBOARDING_ANSWER: Final = f"{ONBOARDING_PAGE}/answer"


def page_routes(caller: Caller, sessions: Sessions, origin: str) -> APIRouter:
    """The pages, reading and answering through `caller`, for the person `sessions` holds. The
    answer is taken only from `origin`, Change Manager's own."""
    pages = _Pages(caller, sessions, origin)
    routes = APIRouter()
    routes.add_api_route(HOME_PATH, pages.home, methods=["GET"])
    routes.add_api_route(WORK_PAGE, pages.one_work, methods=["GET"])
    routes.add_api_route(ANSWER, pages.answer, methods=["POST"])
    routes.add_api_route(ACCEPTANCE, pages.acceptance, methods=["POST"])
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
        read = self._caller.read(token)
        if read.taken is not Taken.STORED:
            return self._not_read(read, session_id)
        listed = exposures_list(read.exposures) + onboardings_list(read.onboardings)
        return works_page(read.works, read.unread, listed)

    def one_work(self, request: Request) -> Response:
        session_id = request.cookies.get(SESSION_COOKIE)
        token = self._sessions.token_of(session_id)
        if token is None:
            return _signed_out()
        read = self._caller.read(token)
        if read.taken is not Taken.STORED:
            return self._not_read(read, session_id)
        work = _work_named(read.works, request.path_params["work"])
        if work is None:
            return message(404, text.NO_SUCH_WORK, signed_in=True)
        return work_page(work)

    def one_onboarding(self, request: Request) -> Response:
        session_id = request.cookies.get(SESSION_COOKIE)
        token = self._sessions.token_of(session_id)
        if token is None:
            return _signed_out()
        read = self._caller.read(token)
        if read.taken is not Taken.STORED:
            return self._not_read(read, session_id)
        onboarding = _onboarding_of(read.onboardings, request.path_params["member"])
        if onboarding is None:
            return message(404, text.NO_SUCH_ONBOARDING, signed_in=True)
        return onboarding_page(onboarding)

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

    async def _form_body(
        self, request: Request
    ) -> tuple[SecretValue, str | None, bytes] | Response:
        """The person's token, the session's id, and the form's body; or, in this order, a 403 from
        another origin that reads nothing, a 401 signed out, a 400 not a form, or a 413 over the
        cap."""
        if not from_its_own_origin(request.headers, self._origin):
            return message(403, text.ANOTHER_ORIGIN, signed_in=False)
        session_id = request.cookies.get(SESSION_COOKIE)
        token = self._sessions.token_of(session_id)
        if token is None:
            return _signed_out()
        if not is_a_form(request.headers):
            return message(400, text.NOT_A_FORM, signed_in=True)
        body = await body_under_the_cap(request.stream())
        if body is None:
            return message(413, text.TOO_LARGE, signed_in=True)
        return token, session_id, body

    def _answered(
        self, token: SecretValue, session_id: str | None, work: str, number: str, posted: Posted
    ) -> Response:
        """The record read again, and the answer sent only to the version it names, when the
        posted fingerprint is that version's."""
        read = self._read_again(token, session_id)
        if isinstance(read, Response):
            return read
        version = _version_of(_work_named(read.works, work), number)
        if version is None:
            return message(404, text.NO_SUCH_VERSION, signed_in=True)
        if posted.fingerprint != shown_fingerprint(version):
            return message(409, text.VERSION_CHANGED, signed_in=True)
        given = self._caller.answer(token, version, posted.choice, posted.reason)
        return self._sent(given, link_to(work), session_id)

    def _onboarding_answered(
        self, token: SecretValue, session_id: str | None, member: str, posted: Posted
    ) -> Response:
        """The record read again, and the answer sent only to the onboarding the read gives for
        `member`, when the posted fingerprint is that onboarding's."""
        read = self._read_again(token, session_id)
        if isinstance(read, Response):
            return read
        onboarding = _onboarding_of(read.onboardings, member)
        if onboarding is None:
            return message(404, text.NO_SUCH_ONBOARDING, signed_in=True)
        if posted.fingerprint != shown_onboarding_fingerprint(onboarding):
            return message(409, text.ONBOARDING_CHANGED, signed_in=True)
        given = self._caller.answer_onboarding(token, onboarding, posted.choice, posted.reason)
        return self._sent(given, onboarding_link(member), session_id)

    def _marked(self, token: SecretValue, session_id: str | None, work: str) -> Response:
        """The record read again, and the mark sent only for an exposed credential it gives."""
        read = self._read_again(token, session_id)
        if isinstance(read, Response):
            return read
        exposure = next((each for each in read.exposures if each.work == work), None)
        if exposure is None:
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
        """The record read again, and the acceptance sent only when the posted round is the one the
        work stands in. Whether the client may accept it is the instance's to judge."""
        read = self._read_again(token, session_id)
        if isinstance(read, Response):
            return read
        named = _work_named(read.works, work)
        if named is None:
            return message(404, text.NO_SUCH_WORK, signed_in=True)
        if named.place is None or posted_round != str(named.place.round):
            return message(409, text.MOVED_ON, signed_in=True)
        given = self._caller.accept(
            token, named, named.place.round, posted.acceptance, posted.reason
        )
        return self._sent(given, link_to(work), session_id)

    def _read_again(self, token: SecretValue, session_id: str | None) -> ReadAnswer | Response:
        """The record, read again before anything is sent; or a 503 saying nothing was recorded,
        or the refusal's page."""
        read = self._caller.read(token)
        if read.taken is Taken.COULDNT_CHECK:
            return message(503, text.NOT_RECORDED, signed_in=True)
        if read.taken is Taken.REFUSED:
            return self._refused(read.refusal, session_id)
        return read

    def _sent(self, given: IntakeAnswer, back: str | None, session_id: str | None) -> Response:
        """Stored is a 303 to `back`, the page answered from, or home; refused is its page;
        couldn't check is a 503 saying it wasn't recorded."""
        if given.taken is Taken.STORED:
            return RedirectResponse(back or HOME_PATH, 303, headers=PAGE_HEADERS)
        if given.taken is Taken.REFUSED:
            return self._refused(given.refusal, session_id)
        return message(503, text.NOT_RECORDED, signed_in=True)

    def _not_read(self, read: ReadAnswer, session_id: str | None) -> Response:
        if read.taken is Taken.REFUSED:
            return self._refused(read.refusal, session_id)
        return message(503, text.COULDNT_READ, signed_in=True)

    def _refused(self, refusal: Refusal | None, session_id: str | None) -> Response:
        """The page for a refusal: a refused login ends the session and clears its cookie. A
        refused answer always names its refusal; none would get the fixed text the rest get."""
        if refusal is Refusal.LOGIN_REFUSED:
            self._sessions.end(session_id)
            response = message(403, text.LOGIN_ENDED, signed_in=False)
            clear_cookie(response, SESSION_COOKIE)
            return response
        status, said = (
            text.REFUSED[refusal] if refusal is not None else (409, text.REFUSED_OTHERWISE)
        )
        return message(status, said, signed_in=True)


def _signed_out() -> Response:
    return message(401, text.NOT_SIGNED_IN, signed_in=False)


def _work_named(works: tuple[Work, ...], name: str) -> Work | None:
    """The work the read gives by `name`, when it has a page."""
    if link_to(name) is None:
        return None
    return next((work for work in works if work.work == name), None)


def _onboarding_of(onboardings: tuple[Onboarding, ...], member: str) -> Onboarding | None:
    """The onboarding the read gives for `member`, when it has a page."""
    if onboarding_link(member) is None:
        return None
    return next((each for each in onboardings if each.member == member), None)


def _version_of(work: Work | None, number: str) -> Version | None:
    """The work's version with `number`, written as a whole number in ASCII digits."""
    if work is None or not (number.isascii() and number.isdigit()):
        return None
    return next((version for version in work.versions if version.number == int(number)), None)
