"""The reads of the record, which the client's paths (`sds.instance.web.client_paths`) and the
Warden's (`sds.instance.web.wardens_read`) share (HQ decisions D-128 and D-129).

Each person has four (`sds.instance.web.wire.ReadPaths`), and each reads only what it gives:

- a page of the works, `?page=<number>`, as `sds.record.read_the_record.read_a_page` gives it, with
  the client's onboardings, as `sds.record.onboardings` gives them;
- one work, `?work=<name>`, as `read_one_work` gives it: a work, one that couldn't be read, or an
  exposed credential's notice;
- one onboarding, `?member=<name>`, the one proposed last for the member;
- what's in force for each onboarded member, asked for with nothing, as
  `sds.record.parts_in_force` gives it, with each house rule's switch and its reason only on the
  Warden's. A member whose record can't be read is given as that, beside
  the others, and logged by its error's type.

`sds.instance.web.record_reply` states each reply's form. A read adds nothing to the record.

The token is checked with `sds.intake.keeping.who_asked` before what was asked for is looked at, and
that before the members or the record are read, so a refused token, or one that couldn't be checked,
reads neither (rule 30). The checker is the paths' own, and the person it names must be the kind
they expect: a person at the client on the client's, and the Warden on the Warden's. The instance
holds one client, so both give the same works; which works wait is each person's own (`Reader`).

A read gives its reply with 200, and says that no cache may keep it. Its token refused is 400,
naming the `Refusal` member, and so is a name that no work goes by, or no onboarding, or that isn't
one the record could hold. A page that isn't a whole number from 1, or none, is 400 in the error
shape: Change Manager never asks for one, so to a Change Manager of another release it's couldn't
check, never a refusal it would show the person. Couldn't check is 503: a checker that couldn't
check, members or a record that couldn't be read, or a work that can't go in the reply (build
quality 2). Each log line takes its event's prefix from the paths, and names why the record couldn't
be read, or the error's type, never the error's text, which can repeat an entry. Each work that
couldn't be read is logged by why and the error's type, which only the log holds. A read that's
given logs how much it gave, and nothing of what that holds.
"""

from collections.abc import Callable
from dataclasses import dataclass
from types import MappingProxyType
from typing import Annotated, Any, Final

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import QueryParams

from sds.checks.secret_shapes import kinds_in
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.arriving import NO_TOKEN, reply
from sds.instance.web.may_do import MayDo
from sds.instance.web.record_reply import onboarding_reply, page_reply, parts_reply, work_reply
from sds.instance.web.wire import MEMBER, PAGE, WORK, ReadPaths, page_number
from sds.intake.answers import IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    ChecksALogin,
    bytes_over,
    fits_a_text_column,
    is_text,
    who_asked,
)
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.waiting import LimitsAt
from sds.record.onboardings import Onboardings
from sds.record.parts_in_force import UnreadParts, parts_shown
from sds.record.read_the_record import UnreadWork, read_a_page, read_one_work
from sds.record.work_pages import WaitsFor, WorkPages

NOT_CACHED: Final = MappingProxyType({"Cache-Control": "no-store"})
NOT_READ: Final = couldnt_check("the record couldn't be read")
NO_SUCH_WORK: Final = refused(Refusal.NO_SUCH_WORK)
NO_ONBOARDING: Final = refused(Refusal.NO_ONBOARDING)
NOT_A_PAGE: Final = 400

LOG = structlog.get_logger(__name__)


@dataclass(frozen=True, kw_only=True)
class Reader:
    """Whose reads they are: their log lines' prefix, their paths, their login checker and the kind
    of person it must name, the people whose waiting works they're shown, the time limits that
    say which works are late, or None to show none as late, what they may do to a work, and whether
    they're shown each house rule's switch, with its reason, or only which rules are off."""

    prefix: str
    paths: ReadPaths
    checker: ChecksALogin
    expects: ActorKind
    waits_for: frozenset[WaitsFor]
    limits: Callable[[], LimitsAt | None]
    may_do: MayDo
    switches: bool


def members_of(prefix: str, path: str, members: Callable[[], object]) -> object:
    """The client's members, or `Unread` naming the error's type: never its text."""
    try:
        return members()
    except Exception as error:
        # Not swallowed: logged by the error's type, and unread members give couldn't check.
        error_type = type(error).__name__
        LOG.warning(f"{prefix} members unread", path=path, error_type=error_type)
        return Unread(f"the client's members couldn't be read: {error_type}")


@dataclass(frozen=True, kw_only=True)
class _Given:
    """A read's reply, what its log line counts, and each work met that couldn't be read."""

    body: dict[str, Any]
    counts: dict[str, int]
    unread: tuple[UnreadWork, ...] = ()


@dataclass(frozen=True)
class Reads:
    """`reader`'s four reads. `members` gives the client's members, a `Portfolio` or `Unread`."""

    reader: Reader
    record: WorkPages
    members: Callable[[], object]
    onboardings: Onboardings

    def add_to(self, routes: APIRouter, token_of: Callable[[Request], SecretValue | None]) -> None:
        """`token_of` is the dependency that checks Change Manager's credential and gives the call's
        bearer token, or None."""
        paths = self.reader.paths
        for path, read in (
            (paths.page, self._page),
            (paths.work, self._work),
            (paths.onboarding, self._onboarding),
            (paths.parts, self._parts),
        ):
            routes.add_api_route(path, self._route(path, read, token_of), methods=["GET"])

    def _route(
        self,
        path: str,
        read: Callable[[str, QueryParams], _Given | IntakeAnswer],
        token_of: Callable[[Request], SecretValue | None],
    ) -> Callable[..., JSONResponse]:
        def route(
            request: Request, token: Annotated[SecretValue | None, Depends(token_of)]
        ) -> JSONResponse:
            return self._answered(path, token, lambda: read(path, request.query_params))

        return route

    def _answered(
        self, path: str, token: SecretValue | None, read: Callable[[], _Given | IntakeAnswer]
    ) -> JSONResponse:
        """What `read` gives, for the person the checker names; or the answer that comes first."""
        prefix = self.reader.prefix
        if token is None:
            return reply(prefix, path, NO_TOKEN)
        who = who_asked(self.reader.checker, token, expects=self.reader.expects)
        if isinstance(who, IntakeAnswer):
            return reply(prefix, path, who)
        try:
            given = read()
            if isinstance(given, IntakeAnswer):
                return reply(prefix, path, given)
            response = JSONResponse(given.body, headers=NOT_CACHED)
        except HTTPException:
            raise
        except Exception as error:
            # Not swallowed: logged by the error's type, never its text, which can repeat an entry;
            # the answer is couldn't check.
            LOG.warning(f"{prefix} record unread", path=path, error_type=type(error).__name__)
            return reply(prefix, path, NOT_READ)
        for work in given.unread:
            # The work's name is in the reply; its error goes only here, by its type's name.
            LOG.warning(f"{prefix} work unread", path=path, why=work.why.name, error=work.error)
        LOG.info(f"{prefix} read", path=path, **given.counts)
        return response

    def _page(self, path: str, query: QueryParams) -> _Given | IntakeAnswer:
        number = page_number(query.getlist(PAGE))
        if number is None:
            LOG.warning(f"{self.reader.prefix} page refused", path=path)
            raise HTTPException(NOT_A_PAGE)
        page = read_a_page(
            self.record,
            self._members(path),
            number,
            self.reader.waits_for,
            self.reader.limits(),
        )
        if isinstance(page, Unread):
            return self._not_read(path, page)
        shown = self.onboardings.shown()
        return _Given(
            body=page_reply(page, shown),
            counts={
                "works": len(page.works),
                "waiting": len(page.waiting),
                "unread": len(page.unread),
                "onboardings": len(shown),
                "exposures": len(page.exposures),
            },
            unread=page.unread,
        )

    def _work(self, path: str, query: QueryParams) -> _Given | IntakeAnswer:
        name = _name_in(query, WORK)
        if name is None:
            return NO_SUCH_WORK
        work = read_one_work(self.record, self._members(path), name)
        if isinstance(work, Unread):
            return self._not_read(path, work)
        if work is None:
            return NO_SUCH_WORK
        unread = (work,) if isinstance(work, UnreadWork) else ()
        counts = {"works": 1 - len(unread), "unread": len(unread)}
        return _Given(body=work_reply(work, self.reader.may_do), counts=counts, unread=unread)

    def _onboarding(self, _path: str, query: QueryParams) -> _Given | IntakeAnswer:
        member = _name_in(query, MEMBER)
        shown = None if member is None else self.onboardings.shown_for(member)
        if shown is None:
            return NO_ONBOARDING
        return _Given(body=onboarding_reply(shown), counts={"onboardings": 1})

    def _parts(self, path: str, _query: QueryParams) -> _Given:
        members = parts_shown(self.onboardings)
        unread = [each for each in members if isinstance(each, UnreadParts)]
        for each in unread:
            # The member's name is in the reply; its error goes only here, by its type's name.
            LOG.warning(f"{self.reader.prefix} member unread", path=path, error=each.error)
        counts = {"members": len(members) - len(unread), "unread": len(unread)}
        return _Given(body=parts_reply(members, switches=self.reader.switches), counts=counts)

    def _members(self, path: str) -> object:
        return members_of(self.reader.prefix, path, self.members)

    def _not_read(self, path: str, unread: Unread) -> IntakeAnswer:
        LOG.warning(f"{self.reader.prefix} record unread", path=path, reason=unread.reason)
        return NOT_READ


def _name_in(query: QueryParams, parameter: str) -> str | None:
    """The one name the query gives `parameter`, when it's one the record could hold and a reply
    could repeat; otherwise None."""
    given = query.getlist(parameter)
    if len(given) != 1:
        return None
    [name] = given
    if not is_text(name) or bytes_over(name, KEY_TEXT_BYTES) or not fits_a_text_column(name):
        return None
    return None if kinds_in(name) else name
