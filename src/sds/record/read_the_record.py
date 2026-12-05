"""The "read the record" path: every work of one client, as the record holds it.

The client's members arrive as a `Portfolio`, as for the "add a request" path. A work's member and
client are its first entry's: a `Requested` or a `Happened`. An instance holds one client's record,
so a work about a member that isn't in the portfolio means the record or the portfolio is wrong
(build quality 2): the whole read is unread, naming the case and how many such works, and never
their names, members, or entries. One client never sees another's work. A work whose name holds a
secret's shape is the same, so no name given out holds one (rule 23).

Each work is given out whole: its name, its member, every entry in the order added, where it stands,
and each proposal version with its number, its stored content, the fingerprint computed from it, and
whether the client may answer it now (`sds.decide.answering`). A work that can't be read, or whose
first entry isn't a request or a reported fact, is given out by its name as unread, with the reason
by name and never its entries. An entry that holds a secret's shape makes its work unread, so no
entry given out holds one (rule 23).

Works come in the order their first entry was added, by its time, then by name; unread works come
after them, by name. The read adds nothing to the record (rule 28).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from sds.checks.secret_shapes import kinds_in
from sds.decide.answering import CantAnswer, refusal_to_answer_version
from sds.identity_and_secrets.values import Fingerprint
from sds.intake.members import CantReadMembers, members_in
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Entry, Happened, Proposed, Requested
from sds.orchestrator.place import Place, first_entry, where_it_stands
from sds.propose.proposal_version import fingerprint
from sds.record.member_entries import MemberName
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
    try:
        names = tuple(record.works())
    except Exception as error:
        # Not swallowed: the answer is unread, and it names the error. Not its text, which can
        # repeat a row.
        return Unread(f"the record's works can't be listed: {type(error).__name__}")
    secret_names = sum(1 for name in names if kinds_in(name))
    read = [_read(record, name) for name in names if not kinds_in(name)]
    foreign = sum(1 for work in read if type(work) is ShownWork and work.member not in theirs)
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
    shown = sorted((work for work in read if type(work) is ShownWork), key=_order)
    unread = sorted((work for work in read if type(work) is UnreadWork), key=lambda work: work.work)
    return (*shown, *unread)


def _read(record: WorkList, work: str) -> ShownWork | UnreadWork:
    try:
        entries = tuple(record.entries(work))
        for entry in entries:
            screen(entry)
        first = first_entry(work, entries)
        if first is None:
            return UnreadWork(work=work, why=Unreadable.FIRST_ENTRY, error=None)
        place = where_it_stands(work, entries)
        return ShownWork(
            work=work,
            member=MemberName(client=first.client, name=first.member),
            entries=entries,
            place=place,
            versions=tuple(
                _shown(place, entries, entry) for entry in entries if type(entry) is Proposed
            ),
        )
    except Exception as error:
        # Not swallowed: the work is given out as unread, naming the error. Not its text, which can
        # repeat an entry.
        return UnreadWork(work=work, why=Unreadable.ENTRIES, error=type(error).__name__)


def _shown(place: Place | None, entries: tuple[Entry, ...], version: Proposed) -> ShownVersion:
    return ShownVersion(
        number=version.number,
        content=version.version.content(),
        fingerprint=fingerprint(version.version),
        refusal=refusal_to_answer_version(place, entries, version),
    )


def _order(work: ShownWork) -> tuple[datetime, str]:
    """When its first entry was added, then its name."""
    first = next(entry for entry in work.entries if isinstance(entry, (Requested, Happened)))
    return (first.at, work.work)
