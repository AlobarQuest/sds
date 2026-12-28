"""The "read the record" path: a page of one client's works, as the record holds them, and one work,
whole.

The client's members arrive as a `Portfolio`, as for the "add a request" path. A work's member and
client are its first entry's: a `Requested` or a `Happened`. A rotation's first entry, a
`SecretToRotate`, names the client and no member: it's the client's instance's own work. An
exposure's notice (`sds.orchestrator.exposures`), which never moves through the flow, names the
client, and a member or none.

An instance holds one client's record, so a work about another client, or a member that isn't in the
portfolio, means the record or the portfolio is wrong (build quality 2). One client never sees
another's work, so that work isn't shown (rule 12), and nor is one whose name holds a secret's shape
(rule 23). A page gives it as unread, under the fixed name `NOT_NAMED`, with none of its name, its
member, or its entries, and every other work as ever. The read of that work alone is unread, naming
the case. Each is logged, by its id too unless the id holds a secret's shape.

`read_a_page` gives one page's works, newest first, each by its name, its title
(`sds.record.work_title`), its member, and the person it waits for. Beside them, on every page, it
gives each work that waits for a person, whatever page its age puts it on, and each exposure's
notice the client hasn't marked: `sds.record.work_pages` finds the names, and what's read here says
which of them wait (`waits_for`). A marked notice is given on the page its age puts it on. The
page's works are read, and no other.

`read_one_work` reads the work it names, and no other. It gives the work whole: its name, its
member, every entry in the order added, where it stands, and each proposal version with its number,
its stored content, the fingerprint computed from it, and whether the client may answer it now
(`sds.decide.answering`).

A work that can't be read, or whose first entry isn't one of those, is given out by its name as
unread, with the reason by name and never its entries. One that isn't the client's, by the entries
that can be read or by a notice's name, isn't shown, as above. An entry that holds a secret's shape
makes its work unread, so no entry given out holds one (rule 23). What the record holds of itself
(`sds.record.records_own`) is no client's work, so no read here gives it out, unless it can't be
read: then it's unread by name, as a work is.

A read adds nothing to the record (rule 28).
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, cast

import structlog

from sds.checks.secret_shapes import kinds_in
from sds.decide.answering import CantAnswer, refusal_to_answer_version
from sds.identity_and_secrets.values import Fingerprint
from sds.intake.members import CantReadMembers, members_in
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.accepting import refusal_to_accept
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.closing import refusal_to_close
from sds.orchestrator.entries import Entry, Proposed
from sds.orchestrator.exposures import Exposure, exposure_of, exposure_work, is_an_exposure
from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import Place, first_entry, rotation_of, where_it_stands
from sds.orchestrator.waiting import LimitsAt
from sds.propose.proposal_version import fingerprint
from sds.record.errors import UnreadableEntryError
from sds.record.member_entries import MemberName
from sds.record.records_own import holds_only_the_records_own
from sds.record.secret_screen import screen
from sds.record.work_pages import WaitsFor, WorkPages
from sds.record.work_title import title_of

LOG = structlog.get_logger(__name__)


@dataclass(frozen=True, kw_only=True)
class ShownVersion:
    """`refusal` is None when the client may answer the version now."""

    number: int
    content: dict[str, object]
    fingerprint: Fingerprint
    refusal: CantAnswer | CouldntRead | None


@dataclass(frozen=True, kw_only=True)
class ShownWork:
    """`place` is None when the work hasn't entered the flow."""

    work: str
    member: MemberName
    entries: tuple[Entry, ...]
    place: Place | None
    versions: tuple[ShownVersion, ...]


@dataclass(frozen=True, kw_only=True)
class ShownInstancesWork:
    """The client's instance's own work, which names the client and no member. `place` is None
    when the work hasn't entered the flow."""

    work: str
    client: str
    entries: tuple[Entry, ...]
    place: Place | None
    versions: tuple[ShownVersion, ...]


@dataclass(frozen=True, kw_only=True)
class ShownExposure:
    """An exposure's notice, as its entries say it."""

    work: str
    exposure: Exposure


class Unreadable(Enum):
    ENTRIES = "its entries can't be read whole"
    FIRST_ENTRY = "its first entry isn't a request or a reported fact"
    NOT_SHOWN = "it can't be shown"


# What a work that can't be shown goes by, in place of its name.
NOT_NAMED: Final = "a work"


@dataclass(frozen=True, kw_only=True)
class UnreadWork:
    """`work` is its name, or `NOT_NAMED` for one that can't be shown. `error` is the name of
    what was raised, when something was."""

    work: str
    why: Unreadable
    error: str | None


@dataclass(frozen=True, kw_only=True)
class ListedWork:
    """A work as a page lists it. `title` says what it does. `member` is None for the client's
    instance's own work, and `waits_for` when the work waits for no one the read asks about."""

    work: str
    title: str
    member: str | None
    waits_for: WaitsFor | None


@dataclass(frozen=True, kw_only=True)
class RecordPage:
    """Page `number` of `pages`. `works` are the page's, newest first. `waiting` are all the works
    that wait for a person, newest first, so one can be in both. `exposures` are all the notices the
    client hasn't marked, then the page's marked ones. `unread` are the works met that can't be
    read, by name."""

    number: int
    pages: int
    waiting: tuple[ListedWork, ...]
    works: tuple[ListedWork, ...]
    exposures: tuple[ShownExposure, ...]
    unread: tuple[UnreadWork, ...]


type Shown = ShownWork | ShownInstancesWork | ShownExposure


def read_a_page(
    record: WorkPages,
    members: object,
    number: int,
    people: frozenset[WaitsFor],
    limits: LimitsAt | None = None,
) -> RecordPage | Unread:
    """Page `number`, counted from 1, or unread with the reason. `members` is the client's members,
    as a `Portfolio`, or `Unread` with the reason. A work waits only for one of `people`, and for
    the Warden when it's past its limit by `limits`; with none, no work is read as past its
    limit."""
    try:
        found = record.page(number, people, {} if limits is None else limits.arrived_before())
    except Exception as error:
        # Not swallowed: the answer is unread, and it names the error. Not its text, which can
        # repeat a row.
        return Unread(f"the record's works can't be listed: {type(error).__name__}")
    try:
        whose = _whose(members)
    except CantReadMembers as error:
        # Not swallowed: the answer is unread, and its reason is the error's.
        return Unread(str(error))
    read = {
        name: _listed(_read(record, name, whose), people, limits)
        for name in dict.fromkeys((*found.may_wait, *found.names))
    }
    waiting = (read[name] for name in found.may_wait)
    works = (read[name] for name in found.names)
    return RecordPage(
        number=number,
        pages=found.pages,
        waiting=tuple(
            work for work in waiting if type(work) is ListedWork and work.waits_for is not None
        ),
        works=tuple(work for work in works if type(work) is ListedWork),
        exposures=tuple(shown for shown in read.values() if type(shown) is ShownExposure),
        unread=tuple(
            sorted(
                (_unread(work) for work in read.values() if isinstance(work, UnreadWork | _Hidden)),
                key=lambda work: work.work,
            )
        ),
    )


def read_one_work(
    record: WorkPages, members: object, work: str
) -> Shown | UnreadWork | Unread | None:
    """The work named `work`, whole, or None when there's none for the client by that name. A work
    that can't be shown is unread, with the case."""
    try:
        whose = _whose(members)
    except CantReadMembers as error:
        # Not swallowed: the answer is unread, and its reason is the error's.
        return Unread(str(error))
    read = _read(record, work, whose)
    return Unread(f"the record holds a work {read.value}") if isinstance(read, _Hidden) else read


def waits_for(
    work: ShownWork | ShownInstancesWork,
    people: frozenset[WaitsFor],
    limits: LimitsAt | None = None,
) -> WaitsFor | None:
    """The one of `people` the work waits for, read from where it stands. It waits for the Warden
    while it came to the Warden, is stuck, is stopped, or is past its limit, as the Warden's close
    reads it, and while its change is held; and else for the client, while they may answer one of
    its versions, or accept its round."""
    place = work.place
    if place is None:
        return None
    past = None if limits is None else limits.past(place)
    if WaitsFor.THE_WARDEN in people and _waits_for_the_warden(place, past):
        return WaitsFor.THE_WARDEN
    if WaitsFor.THE_CLIENT in people and (
        refusal_to_accept(place) is None or any(each.refusal is None for each in work.versions)
    ):
        return WaitsFor.THE_CLIENT
    return None


def _waits_for_the_warden(place: Place, past: PastLimit | None) -> bool:
    if place.finished or place.ends_at_once:
        return False
    return place.held_unlifted is not None or refusal_to_close(place, past) is None


class _Hidden(Enum):
    """Why a work can't be shown."""

    SECRET = "whose name holds a secret's shape"
    FOREIGN = "about another client or a member that isn't one of the client's"


@dataclass(frozen=True)
class _Whose:
    """Whose record it is: the client, by name, and their members."""

    client: str
    members: frozenset[MemberName]

    def holds(self, client: str, member: str | None) -> bool:
        if client != self.client:
            return False
        return member is None or MemberName(client=client, name=member) in self.members


def _whose(members: object) -> _Whose:
    theirs = members_in(members)
    # `members_in` took it as a `Portfolio`.
    return _Whose(cast(Portfolio, members).client.name, theirs)


type _Read = Shown | UnreadWork | _Hidden | None


def _listed(
    read: _Read, people: frozenset[WaitsFor], limits: LimitsAt | None
) -> ListedWork | ShownExposure | UnreadWork | _Hidden | None:
    """What a page gives of the work."""
    if not isinstance(read, ShownWork | ShownInstancesWork):
        return read
    member = read.member.name if isinstance(read, ShownWork) else None
    try:
        return ListedWork(
            work=read.work,
            title=title_of(read.entries),
            member=member,
            waits_for=waits_for(read, people, limits),
        )
    except Exception as error:
        # Not swallowed: the work is given out as unread, naming the error.
        return _entries_unread(read.work, error)


def _unread(work: UnreadWork | _Hidden) -> UnreadWork:
    if isinstance(work, UnreadWork):
        return work
    return UnreadWork(work=NOT_NAMED, why=Unreadable.NOT_SHOWN, error=None)


def _entries_unread(work: str, error: Exception) -> UnreadWork:
    """Not the error's text, which can repeat an entry."""
    return UnreadWork(work=work, why=Unreadable.ENTRIES, error=type(error).__name__)


def _read(record: WorkPages, work: str, whose: _Whose) -> _Read:
    """The work; or None for what the record holds of itself, and for a work it holds nothing of,
    as one the Warden deleted once it was listed."""
    if kinds_in(work):
        LOG.error("a work can't be shown", why=_Hidden.SECRET.value)
        return _Hidden.SECRET
    if _names_another(work, whose):
        return _foreign(work)
    try:
        entries = tuple(record.entries(work))
        if holds_only_the_records_own(entries):
            return None
        if not _is_theirs(work, entries, whose):
            return _foreign(work)
        return _whole(work, entries)
    except UnreadableEntryError as error:
        # Not swallowed: the work is given out as unread, naming the error, or as not shown when
        # what can be read of it says it isn't the client's.
        if not _is_theirs(work, error.readable, whose):
            return _foreign(work)
        return _entries_unread(work, error)
    except Exception as error:
        # Not swallowed: the work is given out as unread, naming the error.
        return _entries_unread(work, error)


def _foreign(work: str) -> _Hidden:
    """Its id holds no secret's shape, so it's logged."""
    LOG.error("a work can't be shown", why=_Hidden.FOREIGN.value, work=work)
    return _Hidden.FOREIGN


def _names_another(work: str, whose: _Whose) -> bool:
    """Whether the work is a notice whose name says another client's."""
    theirs = exposure_work(whose.client, "").removesuffix('""]')
    return is_an_exposure(work) and not work.startswith(theirs)


def _is_theirs(work: str, entries: tuple[Entry, ...], whose: _Whose) -> bool:
    """Whether the work is the client's, or its entries don't say whose it is."""
    first = first_entry(work, entries)
    if first is not None:
        return whose.holds(first.client, first.member)
    rotation = rotation_of(work, entries)
    if rotation is not None:
        return whose.holds(rotation.client, None)
    exposure = exposure_of(work, entries)
    return exposure is None or whose.holds(exposure.exposed.client, exposure.exposed.member)


def _whole(work: str, entries: tuple[Entry, ...]) -> Shown | UnreadWork:
    for entry in entries:
        screen(entry)
    place = where_it_stands(work, entries)
    versions = tuple(_shown(place, entries, entry) for entry in entries if type(entry) is Proposed)
    first = first_entry(work, entries)
    if first is not None:
        member = MemberName(client=first.client, name=first.member)
        return ShownWork(work=work, member=member, entries=entries, place=place, versions=versions)
    rotation = rotation_of(work, entries)
    if rotation is not None:
        return ShownInstancesWork(
            work=work, client=rotation.client, entries=entries, place=place, versions=versions
        )
    exposure = exposure_of(work, entries)
    if exposure is not None:
        return ShownExposure(work=work, exposure=exposure)
    return UnreadWork(work=work, why=Unreadable.FIRST_ENTRY, error=None)


def _shown(place: Place | None, entries: tuple[Entry, ...], version: Proposed) -> ShownVersion:
    return ShownVersion(
        number=version.number,
        content=version.version.content(),
        fingerprint=fingerprint(version.version),
        refusal=refusal_to_answer_version(place, entries, version),
    )
