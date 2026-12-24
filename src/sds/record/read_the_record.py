"""The "read the record" path: a page of one client's works, as the record holds them, and one work,
whole.

The client's members arrive as a `Portfolio`, as for the "add a request" path. A work's member and
client are its first entry's: a `Requested` or a `Happened`. A rotation's first entry, a
`SecretToRotate`, names the client and no member: it's the client's instance's own work. An
exposure's notice (`sds.orchestrator.exposures`), which never moves through the flow, names the
client, and a member or none. An instance holds one client's record, so a work about another client,
or a member that isn't in the portfolio, means the record or the portfolio is wrong (build quality
2): the read that meets one is unread, naming the case and how many such works, and never their
names, members, or entries. One client never sees another's work. A work whose name holds a
secret's shape is the same, so no name given out holds one (rule 23).

`read_a_page` gives one page's works, newest first, each by its name, its member, and the person it
waits for. Beside them, on every page, it gives each work that waits for a person, whatever page its
age puts it on, and each exposure's notice the client hasn't marked: `sds.record.work_pages` finds
the names, and what's read here says which of them wait (`waits_for`). A marked notice is given on
the page its age puts it on. The page's works are read, and no other.

`read_one_work` reads the work it names, and no other. It gives the work whole: its name, its
member, every entry in the order added, where it stands, and each proposal version with its number,
its stored content, the fingerprint computed from it, and whether the client may answer it now
(`sds.decide.answering`).

A work that can't be read, or whose first entry isn't one of those, is given out by its name as
unread, with the reason by name and never its entries. An entry that holds a secret's shape makes
its work unread, so no entry given out holds one (rule 23). The record's own backups
(`sds.record.record_backups`) are no client's work, so no read here gives them out, unless they
can't be read: then they're unread by name, as a work is.

A read adds nothing to the record (rule 28).
"""

from dataclasses import dataclass
from enum import Enum
from typing import cast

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
from sds.orchestrator.exposures import Exposure, exposure_of
from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import Place, first_entry, rotation_of, where_it_stands
from sds.orchestrator.waiting import LimitsAt
from sds.propose.proposal_version import fingerprint
from sds.record.member_entries import MemberName
from sds.record.record_backups import RecordBackedUp
from sds.record.secret_screen import screen
from sds.record.work_pages import WaitsFor, WorkPages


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


@dataclass(frozen=True, kw_only=True)
class UnreadWork:
    """`error` is the name of what was raised, when something was."""

    work: str
    why: Unreadable
    error: str | None


@dataclass(frozen=True, kw_only=True)
class ListedWork:
    """A work as a page lists it. `member` is None for the client's instance's own work, and
    `waits_for` when the work waits for no one the read asks about."""

    work: str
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
    read = _read_each(record, members, (*found.may_wait, *found.names))
    if isinstance(read, Unread):
        return read
    works = {
        name: _listed(shown, people, limits)
        for name, shown in read.items()
        if isinstance(shown, (ShownWork, ShownInstancesWork))
    }
    waiting = (works[name] for name in found.may_wait if name in works)
    return RecordPage(
        number=number,
        pages=found.pages,
        waiting=tuple(work for work in waiting if work.waits_for is not None),
        works=tuple(works[name] for name in found.names if name in works),
        exposures=tuple(shown for shown in read.values() if type(shown) is ShownExposure),
        unread=tuple(
            sorted(
                (work for work in read.values() if type(work) is UnreadWork),
                key=lambda work: work.work,
            )
        ),
    )


def read_one_work(
    record: WorkPages, members: object, work: str
) -> Shown | UnreadWork | Unread | None:
    """The work named `work`, whole, or None when there's none for the client by that name."""
    read = _read_each(record, members, (work,))
    return read if isinstance(read, Unread) else read.get(work)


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


def _listed(
    work: ShownWork | ShownInstancesWork, people: frozenset[WaitsFor], limits: LimitsAt | None
) -> ListedWork:
    member = work.member.name if isinstance(work, ShownWork) else None
    return ListedWork(work=work.work, member=member, waits_for=waits_for(work, people, limits))


def _read_each(
    record: WorkPages, members: object, names: tuple[str, ...]
) -> dict[str, Shown | UnreadWork] | Unread:
    """Each work named that the record holds, read once, in the order named; or unread, with the
    reason, when one isn't the client's or its name holds a secret's shape."""
    try:
        theirs = members_in(members)
    except CantReadMembers as error:
        # Not swallowed: the answer is unread, and its reason is the error's.
        return Unread(str(error))
    client = cast(Portfolio, members).client.name  # `members_in` took it as a `Portfolio`.
    once = tuple(dict.fromkeys(names))
    clean = tuple(name for name in once if not kinds_in(name))
    found = {name: _read(record, name) for name in clean}
    read = {name: work for name, work in found.items() if work is not None}
    foreign = sum(
        1
        for work in read.values()
        if not isinstance(work, UnreadWork) and not _is_theirs(work, client, theirs)
    )
    problems = [
        f"{count} {'work' if count == 1 else 'works'} {case}"
        for count, case in (
            (len(once) - len(clean), "whose name holds a secret's shape"),
            (foreign, "about another client or a member that isn't one of the client's"),
        )
        if count
    ]
    return Unread(f"the record holds {' and '.join(problems)}") if problems else read


def _is_theirs(work: Shown, client: str, members: frozenset[MemberName]) -> bool:
    if isinstance(work, ShownWork):
        return work.member in members
    if isinstance(work, ShownInstancesWork):
        return work.client == client
    exposed = work.exposure.exposed
    if exposed.client != client:
        return False
    return exposed.member is None or MemberName(client=client, name=exposed.member) in members


def _read(record: WorkPages, work: str) -> Shown | UnreadWork | None:
    """The work, or None for the record's own backups and for a work the record holds nothing of,
    as one the Warden deleted once it was listed."""
    try:
        entries = tuple(record.entries(work))
        for entry in entries:
            screen(entry)
        place = where_it_stands(work, entries)
    except Exception as error:
        # Not swallowed: the work is given out as unread, naming the error. Not its text, which can
        # repeat an entry.
        return UnreadWork(work=work, why=Unreadable.ENTRIES, error=type(error).__name__)
    if all(type(entry) is RecordBackedUp for entry in entries):
        return None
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
