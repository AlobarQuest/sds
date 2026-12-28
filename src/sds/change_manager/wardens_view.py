"""The Warden's view in Change Manager: the Warden's sign-in, kept apart from the client's, and the
Warden's pages, for viewing and for the Warden's own acts on a work (HQ decisions D-128, D-129, and
D-131; rules 7, 21, 23, 26, and 30).

The Warden signs in at the login service Change Manager's settings name, as the Warden's view, by
the client's PKCE sign-in (`sign_in_routes.WARDENS_WAY`, `sign_in_parts.wardens_sign_in_parts`).
`WardensSignIn` holds that sign-in's parts, its pending sign-ins, and its sessions, apart from the
client's: a client's session is never in the Warden's sessions, nor the Warden's in the client's,
so the client's pages never reach the Warden's reads and the Warden's session never reaches
the client's works or answer forms (rule 26).

`GET /warden` is the list of this client's works. Signed out, or with a client's session, it's a
page that links to the Warden's sign-in, which returns to the same page, and reads nothing; so is
every page of the view. Signed in
as the Warden, it reads a page of the works by the instance's Warden's reads (`wire.WARDENS_READS`)
with the Warden's token: a link to the client's directives and version limits, each onboarding
proposed, linked to its page, then every work that waits for a person, the client or the Warden,
then the page's works, newest first, each with its member and whom it waits for, linked to its page,
and each work met that couldn't be read. `?page=<number>` says which page, as on the client's
(`page_routes`).

`GET /warden/works/{work}` is one work with its record, from a read of that work alone: its member,
where it stands, each proposal version's fingerprint and parts, and what happened. `GET
/warden/onboarding/{member}` is the onboarding proposed for a member (D-174), from a read of it
alone: its fingerprint, footprint, what's missing, each feature's readiness, and the client's
answer, or that there's none. `GET /warden/directives` is each onboarded member's directives,
version limits, as the client's page shows them (`directive_pages`) and with no form, and its house
rules 4 and 5, each with the form that switches it (`house_rule_pages`). A name with no work or no
onboarding is a 404 page.

A work's page has a form to close it, to retry it, and to lift its hold, each with a box to confirm
(`act_forms`), and each only while the read says the act has an effect. Each posts to `POST
/warden/works/{work}/seen/{entries}/<close, retry, or lift>`, which takes the steps of the client's
forms (`posted_form`), with the Warden's session alone; then the work is read again, and the act is
sent only when the work's record still holds as many entries as the page showed, or it's a 409: the
record is only added to, so an old form never acts on what the Warden hasn't seen. When that read
gives no work, the page says nothing was sent, and when it couldn't check, that SDS can't tell
whether the act was recorded, since the same form may have been sent before. Whether the
Warden may do it is the instance's to judge. Stored is a 303 to the work's page.

`POST /warden/directives/switch` takes a house rule's switch, through the same steps of
`posted_form` with the Warden's session alone, and sends it with the count of switches the form
posted, so one made on an old page is the instance's to refuse. Nothing is read before it. Stored is
a 303 to the page of directives. Refused is a 409 in fixed text (`house_rule_text`), and couldn't
check a 503 that says SDS can't tell whether the switch was recorded. Each page that says a switch
wasn't taken holds the reason the Warden typed (`typed_text`), and `POST
/warden/directives/switch/again` goes back to the form with it: through the same steps, then the
page of directives from a read of it now, with the reason in the rule's box, and no switch sent. No
page answers,
approves, accepts, or sets a directive: only the client does (rule 7). A login the instance refuses
ends the Warden's session and clears its cookie, and of something sent the page says that nothing
was recorded; another refusal is fixed text; a read that couldn't
check is a 503 that lists no work, never an empty list, and so is a work that couldn't be read. The
pages never show the token or the session's id, and log nothing: the caller logs the read.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Final

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from sds.change_manager import act_text, directive_text, house_rule_text
from sds.change_manager import page_text as text
from sds.change_manager.act_forms import WARDENS_FORMS, is_confirmed, wardens_forms
from sds.change_manager.caller import Caller, Exposure, HouseRuleSwitch, ReadAnswer, Work
from sds.change_manager.directive_pages import directives_link, members_shown
from sds.change_manager.entry_text import TO_THE_WARDEN
from sds.change_manager.house_rule_pages import (
    SWITCH_PATH,
    posted_switch,
    switch_again,
    switch_boxes,
    switch_typed,
    switches_shown,
)
from sds.change_manager.onboarding_pages import wardens_onboarding
from sds.change_manager.own_pages import WARDENS_PAGES, link_under
from sds.change_manager.page_routes import NONE_BY_THE_NAME, page_asked
from sds.change_manager.pages import (
    PAGE_HEADERS,
    entries_shown,
    linked,
    member_shown,
    no_works,
    page,
    page_links,
    said_page,
    signed_out,
    unread_list,
    where_shown,
    why_unread,
    work_named,
    works_list,
)
from sds.change_manager.parts_reading import MemberParts
from sds.change_manager.pending_sign_ins import PendingSignIns
from sds.change_manager.posted_form import Says, Visit, form_body, visit_of
from sds.change_manager.reading import ListedOnboarding, ListedWork, Page, UnreadWork
from sds.change_manager.sessions import Sessions
from sds.change_manager.shown import escaped
from sds.change_manager.sign_in_parts import (
    WARDENS_DIRECTIVES_PATH,
    WARDENS_ONBOARDING_PATH,
    WARDENS_PATH,
    WARDENS_WORKS_PATH,
    SignInParts,
)
from sds.change_manager.sign_in_routes import WARDENS_SESSION_COOKIE, clear_cookie
from sds.change_manager.typed_text import AGAIN, NOTHING_TYPED, Boxes, Typed, reopened
from sds.change_manager.version_shown import version_shown
from sds.instance.web.wire import THE_CLIENT, THE_WARDEN, WARDENS_READS
from sds.intake.answers import Refusal, Taken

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


def wardens_page_routes(caller: Caller, sessions: Sessions, origin: str) -> APIRouter:
    """The Warden's pages, reading and acting through `caller` for the Warden `sessions` holds. An
    act is taken only from `origin`, Change Manager's own."""
    pages = _WardensPages(caller, sessions, origin)
    routes = APIRouter()
    for path, name, shown in (
        (WARDENS_PATH, None, pages.all_work),
        (WARDENS_DIRECTIVES_PATH, None, pages.directives),
        (WARDENS_WORKS_PATH, "work", pages.one_work),
        (WARDENS_ONBOARDING_PATH, "member", pages.one_onboarding),
    ):
        route = path if name is None else f"{path}/{{{name}:path}}"
        routes.add_api_route(route, pages.signed_in(path, name, shown), methods=["GET"])
    for form in WARDENS_FORMS:
        path = _act_path(f"{WARDENS_WORKS_PATH}/{{work:path}}", "{entries}", form.act)
        routes.add_api_route(path, pages.takes(form.act), methods=["POST"])
    routes.add_api_route(SWITCH_PATH, pages.switch, methods=["POST"])
    routes.add_api_route(f"{SWITCH_PATH}{AGAIN}", pages.switch_again, methods=["POST"])
    return routes


def _act_path(work_link: str, entries: int | str, act: str) -> str:
    return f"{work_link}/seen/{entries}/{act}"


class _WardensPages:
    def __init__(self, caller: Caller, sessions: Sessions, origin: str) -> None:
        self._caller = caller
        self._sessions = sessions
        self._origin = origin

    def signed_in(
        self,
        path: str,
        name: str | None,
        shown: Callable[[Request, Visit], Response | ReadAnswer[Any]],
    ) -> Callable[[Request], Response]:
        """The route at `path`, or, with a `name`, under it by that parameter, that gives what
        `shown` makes for the Warden's visit, or, signed out, the page to sign in and return. A read
        that gave nothing is its answer's page."""

        def route(request: Request) -> Response:
            link = path if name is None else link_under(path, request.path_params[name])
            visit = visit_of(
                request, self._sessions, WARDENS_SESSION_COOKIE, partial(_message, back=link)
            )
            if visit is None:
                return signed_out(200, text.WARDENS_SIGNED_OUT, WARDENS_PAGES, link)
            return self._given(shown(request, visit), visit)

        return route

    def _given(self, given: Response | ReadAnswer[Any], visit: Visit) -> Response:
        return given if isinstance(given, Response) else self._not_read(given, visit)

    def all_work(self, request: Request, visit: Visit) -> Response | ReadAnswer[Page]:
        number = page_asked(request)
        if number is None:
            return _said(400, text.NO_SUCH_PAGE)
        read = self._caller.read_page(WARDENS_READS, visit.token, number)
        if read.given is None:
            return read
        if number > read.given.pages:
            return _said(404, text.NO_SUCH_PAGE)
        return _all_work(read.given)

    def directives(
        self,
        _request: Request,
        visit: Visit,
        boxes_on: Callable[[tuple[MemberParts, ...]], Boxes] = lambda _members: NOTHING_TYPED,
    ) -> Response | ReadAnswer[Any]:
        """The page, from a read of it now, with the text `boxes_on` puts in its forms."""
        read = self._caller.read_parts(WARDENS_READS, visit.token)
        if read.taken is Taken.COULDNT_CHECK:
            return visit.says(503, directive_text.COULDNT_READ, signed_in=True)
        if read.given is None:
            return read
        boxes = boxes_on(read.given)
        shown = members_shown(read.given, forms=False, rules=switches_shown, boxes=boxes)
        said = f"<p>{directive_text.WARDENS_SAYS}</p><p>{house_rule_text.WARDENS_SAYS}</p>"
        body = reopened(f"{said}{shown}{_back()}", boxes)
        return page(200, directive_text.HEADING, body, signed_in=True)

    def one_work(self, request: Request, visit: Visit) -> Response | ReadAnswer[Any]:
        name = request.path_params["work"]
        if link_under(WARDENS_WORKS_PATH, name) is None:
            return _said(404, text.WARDENS_NO_SUCH_WORK)
        read = self._caller.read_work(WARDENS_READS, visit.token, name)
        if read.refusal in NONE_BY_THE_NAME or isinstance(read.given, Exposure):
            return _said(404, text.WARDENS_NO_SUCH_WORK)
        if read.given is None:
            return read
        if isinstance(read.given, UnreadWork):
            return _said(503, f"{text.WORK_COULDNT_BE_READ} {why_unread(read.given)}")
        return _one_work(read.given)

    def one_onboarding(self, request: Request, visit: Visit) -> Response | ReadAnswer[Any]:
        member = request.path_params["member"]
        if link_under(WARDENS_ONBOARDING_PATH, member) is None:
            return _said(404, text.WARDENS_NO_SUCH_ONBOARDING)
        read = self._caller.read_onboarding(WARDENS_READS, visit.token, member)
        if read.refusal in NONE_BY_THE_NAME:
            return _said(404, text.WARDENS_NO_SUCH_ONBOARDING)
        if read.given is None:
            return read
        return page(
            200, text.WARDENS_TITLE, wardens_onboarding(read.given) + _back(), signed_in=True
        )

    def takes(self, act: str) -> Callable[[Request], Awaitable[Response]]:
        """The route that takes the form of `act`."""

        async def route(request: Request) -> Response:
            work, seen = request.path_params["work"], request.path_params["entries"]
            says = partial(_message, back=link_under(WARDENS_WORKS_PATH, work))
            given = await self._form_body(request, says)
            if isinstance(given, Response):
                return given
            visit, body = given
            if not is_confirmed(body):
                return _said(400, act_text.NOT_CONFIRMED)
            return await run_in_threadpool(self._acted, visit, act, work, seen)

        return route

    async def _form_body(
        self,
        request: Request,
        says: Says,
        typed_in: Callable[[bytes], Typed | None] | None = None,
    ) -> tuple[Visit, bytes] | Response:
        return await form_body(
            request,
            origin=self._origin,
            sessions=self._sessions,
            cookie=WARDENS_SESSION_COOKIE,
            says=says,
            typed_in=typed_in,
        )

    def _acted(self, visit: Visit, act: str, name: str, seen: str) -> Response:
        """The work read again, and the act sent only when its record still holds as many entries as
        the Warden saw, `seen`."""
        link = link_under(WARDENS_WORKS_PATH, name)
        if link is None:
            return _said(404, act_text.NO_SUCH_WORK)
        read = self._caller.read_work(WARDENS_READS, visit.token, name)
        if read.refusal in NONE_BY_THE_NAME or isinstance(read.given, Exposure):
            return _said(404, act_text.NO_SUCH_WORK)
        if read.refusal is Refusal.LOGIN_REFUSED:
            return self._login_ended(visit, act_text.LOGIN_ENDED)
        if read.taken is Taken.REFUSED:
            return _said(409, act_text.READ_REFUSED)
        work = read.given
        if work is None or isinstance(work, UnreadWork):
            return _said(503, act_text.COULDNT_CHECK)
        if work.place is None or seen != str(len(work.entries)):
            return _said(409, text.MOVED_ON)
        given = self._caller.act(visit.token, act, work)
        if given.taken is Taken.STORED:
            return RedirectResponse(link, 303, headers=PAGE_HEADERS)
        if given.refusal is None:
            return _said(503, act_text.COULDNT_CHECK)
        if given.refusal is Refusal.LOGIN_REFUSED:
            return self._login_ended(visit, act_text.LOGIN_ENDED)
        return _said(409, act_text.CANT_ACT.get(given.refusal, text.REFUSED_OTHERWISE))

    async def switch(self, request: Request) -> Response:
        given = await self._form_body(request, _switch_message, switch_typed)
        if isinstance(given, Response):
            return given
        visit, body = given
        posted = posted_switch(body)
        if posted is None:
            return visit.says(400, text.NOT_A_FORM, signed_in=True)
        return await run_in_threadpool(self._switched, visit, posted)

    async def switch_again(self, request: Request) -> Response:
        given = await self._form_body(request, _switch_message, switch_typed)
        if isinstance(given, Response):
            return given
        visit, body = given
        typed = switch_again(body)
        if typed is None:
            return visit.says(400, text.NOT_A_FORM, signed_in=True)
        shown = await run_in_threadpool(
            self.directives, request, visit, lambda members: switch_boxes(members, typed)
        )
        return self._given(shown, visit)

    def _switched(self, visit: Visit, posted: HouseRuleSwitch) -> Response:
        given = self._caller.switch_house_rule(visit.token, posted)
        if given.taken is Taken.STORED:
            return RedirectResponse(WARDENS_DIRECTIVES_PATH, 303, headers=PAGE_HEADERS)
        if given.refusal is None:
            return visit.says(503, house_rule_text.CANT_TELL, signed_in=True)
        if given.refusal is Refusal.LOGIN_REFUSED:
            return self._login_ended(visit, act_text.LOGIN_ENDED)
        said = house_rule_text.REFUSED[given.refusal]
        kept = text.still_here(given.refusal)
        return visit.says(409, said, signed_in=True, still_here=kept)

    def _login_ended(self, visit: Visit, said: str = text.WARDENS_LOGIN_ENDED) -> Response:
        self._sessions.end(visit.session_id)
        response = visit.says(403, said, signed_in=False)
        clear_cookie(response, WARDENS_SESSION_COOKIE)
        return response

    def _not_read(self, read: ReadAnswer[Any], visit: Visit) -> Response:
        if read.refusal is Refusal.LOGIN_REFUSED:
            return self._login_ended(visit)
        if read.taken is Taken.REFUSED:
            return visit.says(409, text.WARDENS_REFUSED, signed_in=True)
        return visit.says(503, text.WARDENS_COULDNT_READ, signed_in=True)


def _said(status: int, said: str) -> Response:
    """A page that says `said`, fixed text, with a link to the list."""
    return said_page(status, text.WARDENS_TITLE, said, WARDENS_PAGES.home_link())


def _message(
    status: int,
    said: str,
    *,
    signed_in: bool,
    back: str | None = None,
    typed: Typed | None = None,
    still_here: str = text.STILL_HERE,
) -> Response:
    """`_said`'s page, or, not `signed_in`, one to sign in as the Warden and return to `back`."""
    if not signed_in:
        return signed_out(status, said, WARDENS_PAGES, back, typed)
    return said_page(status, text.WARDENS_TITLE, said, WARDENS_PAGES.home_link(), typed, still_here)


def _switch_message(
    status: int,
    said: str,
    *,
    signed_in: bool,
    typed: Typed | None = None,
    still_here: str = text.STILL_HERE,
) -> Response:
    """The same for the page of directives, with a link to it."""
    if not signed_in:
        return signed_out(status, said, WARDENS_PAGES, WARDENS_DIRECTIVES_PATH, typed)
    link = f'<a href="{WARDENS_DIRECTIVES_PATH}">{directive_text.BACK}</a>'
    return said_page(status, directive_text.HEADING, said, link, typed, still_here)


def _back() -> str:
    return f"<p>{WARDENS_PAGES.home_link()}</p>"


def _all_work(listed: Page) -> Response:
    works = works_list(text.WARDENS_ALL_WORKS, listed.works, _listed)
    works = works or no_works(listed, text.WARDENS_NO_WORKS)
    body = (
        f"{directives_link(WARDENS_DIRECTIVES_PATH)}"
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
    title = linked(link_under(WARDENS_WORKS_PATH, work.work), work.title)
    member = escaped(member_shown(work.member, TO_THE_WARDEN))
    return f"{title}: {member}.{WAITS_FOR_TEXT[work.waits_for]}{work_named(work.work)}"


def _acts(work: Work) -> str:
    """The form of each act the read says the Warden may do now, when the work has a link."""
    link = link_under(WARDENS_WORKS_PATH, work.work)
    if link is None or work.place is None:
        return ""
    forms = "".join(
        form.shown(escaped(_act_path(link, len(work.entries), form.act)))
        for form in wardens_forms(work.place)
    )
    return f"<h2>{act_text.WARDENS_ACTS}</h2>{forms}" if forms else ""


def _one_work(work: Work) -> Response:
    """One work and its record, with the forms of the acts the Warden may do."""
    versions = "".join(
        f"<section><h3>{text.VERSION} {version.number}</h3>"
        f"{version_shown(version, TO_THE_WARDEN)}</section>"
        for version in work.versions
    )
    body = (
        f"<p>{escaped(work.client)}: {escaped(member_shown(work.member, TO_THE_WARDEN))}</p>"
        f"<h2>{text.WHERE_IT_STANDS}</h2>{where_shown(work, TO_THE_WARDEN)}{_acts(work)}"
        f"<h2>{text.VERSIONS}</h2>{versions or f'<p>{text.NO_VERSIONS}</p>'}"
        f"<h2>{text.WHAT_HAPPENED}</h2>{entries_shown(work, TO_THE_WARDEN)}"
        f"{work_named(work.work)}{_back()}"
    )
    return page(200, work.title, body, signed_in=True)
