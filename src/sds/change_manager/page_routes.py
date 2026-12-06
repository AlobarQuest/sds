"""Change Manager's pages: the client's works, one work's page, and the answer to a proposal version
(HQ decisions D-106 and D-129; rules 23, 30, and 31).

- `GET /`: signed out, a page with a link to sign in. Signed in, every work the read gives, each
  linked to its page, and each work the instance couldn't read.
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

Signed out, with no session or one that ended, a work's page and the answer are the same 401 page,
whether the work exists or not, and read and send nothing. A read or an answer the instance
refuses as `LOGIN_REFUSED` ends the session and clears its cookie: the token expired, or the person
isn't the client's login, and Change Manager can't tell which. Any other refusal is its fixed text
(`page_text.REFUSED`). A read that couldn't check is a 503, never an empty list or a 404; an
answer that couldn't check, or whose read again couldn't, is a 503 saying it wasn't recorded, and
it's never sent again. No page repeats the posted reason, the token, or the session's id, and the
routes log nothing: the caller logs each call's path, status, and answer.
"""

from typing import Final

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from sds.change_manager import page_text as text
from sds.change_manager.answer_form import Posted, body_under_the_cap, is_a_form, posted_answer
from sds.change_manager.caller import Caller, ReadAnswer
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
from sds.change_manager.sign_in_parts import HOME_PATH, WORKS_PATH, from_its_own_origin
from sds.change_manager.sign_in_routes import SESSION_COOKIE, clear_cookie
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import Refusal, Taken

WORK_PAGE: Final = f"{WORKS_PATH}/{{work:path}}"
ANSWER: Final = f"{WORK_PAGE}/versions/{{number}}/answer"


def page_routes(caller: Caller, sessions: Sessions, origin: str) -> APIRouter:
    """The pages, reading and answering through `caller`, for the person `sessions` holds. The
    answer is taken only from `origin`, Change Manager's own."""
    pages = _Pages(caller, sessions, origin)
    routes = APIRouter()
    routes.add_api_route(HOME_PATH, pages.home, methods=["GET"])
    routes.add_api_route(WORK_PAGE, pages.one_work, methods=["GET"])
    routes.add_api_route(ANSWER, pages.answer, methods=["POST"])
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
        return works_page(read.works, read.unread)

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

    async def answer(self, request: Request) -> Response:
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
        posted = posted_answer(body)
        if posted is None:
            return message(400, text.NOT_A_FORM, signed_in=True)
        work, number = request.path_params["work"], request.path_params["number"]
        return await run_in_threadpool(self._answered, token, session_id, work, number, posted)

    def _answered(
        self, token: SecretValue, session_id: str | None, work: str, number: str, posted: Posted
    ) -> Response:
        """The record read again, and the answer sent only to the version it names, when the
        posted fingerprint is that version's."""
        read = self._caller.read(token)
        if read.taken is Taken.COULDNT_CHECK:
            return message(503, text.NOT_RECORDED, signed_in=True)
        if read.taken is Taken.REFUSED:
            return self._refused(read.refusal, session_id)
        version = _version_of(_work_named(read.works, work), number)
        if version is None:
            return message(404, text.NO_SUCH_VERSION, signed_in=True)
        if posted.fingerprint != shown_fingerprint(version):
            return message(409, text.VERSION_CHANGED, signed_in=True)
        given = self._caller.answer(token, version, posted.choice, posted.reason)
        if given.taken is Taken.STORED:
            return RedirectResponse(link_to(work) or HOME_PATH, 303, headers=PAGE_HEADERS)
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


def _version_of(work: Work | None, number: str) -> Version | None:
    """The work's version with `number`, written as a whole number in ASCII digits."""
    if work is None or not (number.isascii() and number.isdigit()):
        return None
    return next((version for version in work.versions if version.number == int(number)), None)
