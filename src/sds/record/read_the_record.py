"""The "read the record" path: every work of one client, as the record holds it.

The client's members arrive as a `Portfolio`, as for the "add a request" path. A work's member and
client are its first entry's: a `Requested` or a `Happened`. A rotation's first entry, a
`SecretToRotate`, names the client and no member: it's the client's instance's own work, which
`the_instances_own_works` gives out and `read_the_record` leaves out. An instance holds one
client's record, so a work about a member that isn't in the portfolio means the record or the
portfolio is wrong (build quality 2): the whole read is unread, naming the case and how many such
works, and never their names, members, or entries. One client never sees another's work. A work
whose name holds a secret's shape is the same, so no name given out holds one (rule 23).

Each work is given out whole: its name, its member, every entry in the order added, where it stands,
and each proposal version with its number, its stored content, the fingerprint computed from it, and
whether the client may answer it now (`sds.decide.answering`). A work that can't be read, or whose
first entry isn't a request, a reported fact, or a secret to rotate, is given out by its name as
unread, with the reason by name and never its entries. An entry that holds a secret's shape makes
its work unread, so no entry given out holds one (rule 23).

An exposure's notice (`sds.orchestrator.exposures`), which names the client and no member and never
moves through the flow, is the client's too: `the_exposures` gives each out, and `read_the_record`
leaves it out. One that can't be read is given out by `read_the_record` as unread, as a work is.

The record's own backups (`sds.record.record_backups`) are no client's work, so no read here gives
them out, unless they can't be read: then they're unread by name, as a work is.

Works come in the order their first entry was added, by its time, then by name; unread works come
after them, by name. The read adds nothing to the record (rule 28).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import cast

from sds.checks.secret_shapes import kinds_in
from sds.decide.answering import CantAnswer, refusal_to_answer_version
from sds.identity_and_secrets.values import Fingerprint
from sds.intake.members import CantReadMembers, members_in
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Entry, Proposed
from sds.orchestrator.exposures import Exposure, exposure_of
from sds.orchestrator.place import Place, first_entry, rotation_of, where_it_stands
from sds.propose.proposal_version import fingerprint
from sds.record.member_entries import MemberName
from sds.record.record_backups import RecordBackedUp
from sds.record.secret_screen import screen
from sds.record.work_list import WorkList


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


def read_the_record(
    record: WorkList, members: object
) -> tuple[ShownWork | UnreadWork, ...] | Unread:
    """The client's works, or unread with the reason. `members` is the client's members, as a
    `Portfolio`, or `Unread` with the reason."""
    try:
        theirs = members_in(members)
    except CantReadMembers as error:
        # Not swallowed: the answer is unread, and its reason is the error's.
        return Unread(str(error))
    every = _every_work(record)
    if isinstance(every, Unread):
        return every
    secret_names, read = every
    shown = [(at, work) for at, work in _shown_works(read) if type(work) is ShownWork]
    foreign = sum(1 for _, work in shown if work.member not in theirs)
    problems = [
        f"{count} {'work' if count == 1 else 'works'} {case}"
        for count, case in (
            (secret_names, "whose name holds a secret's shape"),
            (foreign, "about a member that isn't one of the client's"),
        )
        if count
    ]
    if problems:
        return Unread(f"the record holds {' and '.join(problems)}")
    unread = sorted((work for work in read if type(work) is UnreadWork), key=lambda work: work.work)
    return (*(work for _, work in sorted(shown, key=_order)), *unread)


def the_instances_own_works(
    record: WorkList, client: str
) -> tuple[ShownInstancesWork, ...] | Unread:
    """`client`'s instance's own works, in the order `read_the_record` gives works, or unread with
    the reason. A work whose name holds a secret's shape, or that names another client, makes the
    whole read unread, as there; a work that can't be read is left to `read_the_record`, which
    names it."""
    every = _every_work(record)
    if isinstance(every, Unread):
        return every
    secret_names, read = every
    if secret_names:
        return Unread(
            f"the record holds {secret_names} {'work' if secret_names == 1 else 'works'}"
            " whose name holds a secret's shape"
        )
    own = [(at, work) for at, work in _shown_works(read) if type(work) is ShownInstancesWork]
    if foreign := sum(1 for _, work in own if work.client != client):
        works = "work" if foreign == 1 else "works"
        return Unread(f"the record holds {foreign} {works} of another client")
    return tuple(work for _, work in sorted(own, key=_order))


def with_the_instances(
    works: tuple[ShownWork | UnreadWork, ...], own: tuple[ShownInstancesWork, ...]
) -> tuple[ShownWork | ShownInstancesWork | UnreadWork, ...]:
    """What `read_the_record` and `the_instances_own_works` gave, as one list in the order each
    gives its own."""
    shown = [
        (work.entries[0].at, work) for work in (*works, *own) if not isinstance(work, UnreadWork)
    ]
    unread = [work for work in works if isinstance(work, UnreadWork)]
    return (*(work for _, work in sorted(shown, key=_order)), *unread)


def the_exposures(record: WorkList, members: object) -> tuple[ShownExposure, ...] | Unread:
    """Every exposure's notice, in the order `read_the_record` gives works, or unread with the
    reason. `members` is the client's members, as for `read_the_record`. A notice that names another
    client, or a member that isn't the client's, makes the whole read unread, as a work's name that
    holds a secret's shape does. A notice that can't be read is left to `read_the_record`, which
    names it."""
    try:
        theirs = members_in(members)
    except CantReadMembers as error:
        # Not swallowed: the answer is unread, and its reason is the error's.
        return Unread(str(error))
    client = cast(Portfolio, members).client.name  # `members_in` took it as a `Portfolio`.
    every = _every_work(record)
    if isinstance(every, Unread):
        return every
    secret_names, read = every
    shown = [(at, work) for at, work in _shown_works(read) if type(work) is ShownExposure]
    foreign = sum(1 for _, shown_one in shown if not _theirs(shown_one, client, theirs))
    problems = [
        f"{count} {'work' if count == 1 else 'works'} {case}"
        for count, case in (
            (secret_names, "whose name holds a secret's shape"),
            (foreign, "about another client or a member that isn't one of the client's"),
        )
        if count
    ]
    if problems:
        return Unread(f"the record holds {' and '.join(problems)}")
    return tuple(work for _, work in sorted(shown, key=_order))


def _theirs(shown: ShownExposure, client: str, members: frozenset[MemberName]) -> bool:
    exposed = shown.exposure.exposed
    if exposed.client != client:
        return False
    return exposed.member is None or MemberName(client=client, name=exposed.member) in members


type _Shown = ShownWork | ShownInstancesWork | ShownExposure
type _Read = tuple[datetime, _Shown] | UnreadWork


def _every_work(record: WorkList) -> tuple[int, list[_Read]] | Unread:
    """How many works' names hold a secret's shape, and every other work, read, but for the record's
    own backups."""
    try:
        names = tuple(record.works())
    except Exception as error:
        # Not swallowed: the answer is unread, and it names the error. Not its text, which can
        # repeat a row.
        return Unread(f"the record's works can't be listed: {type(error).__name__}")
    secret_names = sum(1 for name in names if kinds_in(name))
    read = (_read(record, name) for name in names if not kinds_in(name))
    return secret_names, [work for work in read if work is not None]


def _shown_works(read: list[_Read]) -> list[tuple[datetime, _Shown]]:
    return [work for work in read if isinstance(work, tuple)]


def _read(record: WorkList, work: str) -> _Read | None:
    """The work, with when its first entry was added, or None for the record's own backups."""
    try:
        entries = tuple(record.entries(work))
        for entry in entries:
            screen(entry)
        place = where_it_stands(work, entries)
    except Exception as error:
        # Not swallowed: the work is given out as unread, naming the error. Not its text, which can
        # repeat an entry.
        return UnreadWork(work=work, why=Unreadable.ENTRIES, error=type(error).__name__)
    if entries and all(type(entry) is RecordBackedUp for entry in entries):
        return None
    versions = tuple(_shown(place, entries, entry) for entry in entries if type(entry) is Proposed)
    first = first_entry(work, entries)
    if first is not None:
        member = MemberName(client=first.client, name=first.member)
        shown = ShownWork(work=work, member=member, entries=entries, place=place, versions=versions)
        return first.at, shown
    rotation = rotation_of(work, entries)
    if rotation is not None:
        own = ShownInstancesWork(
            work=work, client=rotation.client, entries=entries, place=place, versions=versions
        )
        return rotation.at, own
    exposure = exposure_of(work, entries)
    if exposure is not None:
        return exposure.exposed.at, ShownExposure(work=work, exposure=exposure)
    return UnreadWork(work=work, why=Unreadable.FIRST_ENTRY, error=None)


def _shown(place: Place | None, entries: tuple[Entry, ...], version: Proposed) -> ShownVersion:
    return ShownVersion(
        number=version.number,
        content=version.version.content(),
        fingerprint=fingerprint(version.version),
        refusal=refusal_to_answer_version(place, entries, version),
    )


def _order(shown: tuple[datetime, _Shown]) -> tuple[datetime, str]:
    """When its first entry was added, then its name."""
    at, work = shown
    return at, work.work
