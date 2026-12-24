"""What the record gives for reading every work it holds, and how one that can't be read is told
apart from the rest. The "read the record" path uses it, and so do the lanes, the waits at Release,
and the read of held updates.

One entry that can't be read makes its whole work unreadable, never the record. `read_work` gives
such a work as an `UnreadWork`, whose member comes from its opening entry, read alone, so a reader
can hold back that member and go on for the others. Work whose opening can't be read either, or
doesn't say, may be anyone's (`is_anyones`). A secret's rotation names no member, so it's no
member's, and nor is an exposure's notice or the record's own backups. Any other error, such as
a database that doesn't answer, says nothing about one work, so it's raised on.

What a scan of every work needs of each is a `Gist`: a value worked out from the work's entries
alone, never from the time, a setting, or another work. So it stays the same until an entry is added
to the work, and `sds.record.works_in_memory` keeps it, and reads no work again before that.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

import structlog

from sds.orchestrator.entries import Entry, Happened, Requested, SecretToRotate
from sds.orchestrator.exposures import is_an_exposure
from sds.orchestrator.place import first_entry
from sds.record.errors import UnreadableEntryError
from sds.record.member_entries import MemberName
from sds.record.record_backups import is_the_records_backups

LOG = structlog.get_logger(__name__)

# The most works a reason names, so that it stays short.
MOST_NAMED: Final = 3
# The kinds of entry that open a work and say whose it is.
OPENINGS: Final = (Requested, Happened, SecretToRotate)


@dataclass(frozen=True, eq=False)
class Gist[T]:
    """What one scan needs of a work: `of` works it out from the work's name and its entries, in the
    record's order, and from nothing else. `name` says which it is."""

    name: str
    of: Callable[[str, Sequence[Entry]], T]


@dataclass(frozen=True)
class UnreadWork:
    """A work whose entries can't all be read, why, and its opening entry when that can be."""

    work: str
    error: UnreadableEntryError
    opening: Entry | None

    @property
    def member(self) -> MemberName | None:
        """The member the work is about, or None when it can't be said."""
        return None if self.opening is None else member_of(self.work, (self.opening,))

    @property
    def is_anyones(self) -> bool:
        """Whether it can't be said whose the work is, so it may be any member's, or a rotation. An
        exposure's notice and the record's own backups are neither, and their names say so."""
        if is_an_exposure(self.work) or is_the_records_backups(self.work):
            return False
        return self.member is None and not isinstance(self.opening, SecretToRotate)

    def may_be_of(self, member: MemberName) -> bool:
        return self.member == member or self.is_anyones


class WorkList(Protocol):
    def works(self) -> Sequence[str]:
        """The name of every work the record holds an entry about, each once, in no set order."""
        ...

    def entries(self, work: str) -> Sequence[Entry]:
        """As `sds.orchestrator.record.Record.entries` says."""
        ...

    def opening(self, work: str) -> Entry | None:
        """The entry that says whose the work is, a request, a member's fact, or a secret to rotate,
        read without the work's other entries. None when it holds none, or more than one. Raises
        `UnreadableEntryError` when it can't be read whole."""
        ...

    def gists[T](
        self, gist: Gist[T], named: Callable[[str], bool] | None = None
    ) -> Mapping[str, T | UnreadWork]:
        """The gist of every work the record holds, as it is now, by the work's name and in the
        order of the names; or of each whose name `named` takes. A work that can't be read, or whose
        gist can't be worked out, is given as unread. Raises when the record can't be read."""
        ...


def member_of(work: str, entries: Sequence[Entry]) -> MemberName | None:
    """The member the work's first entry names, or None when it has no first entry."""
    first = first_entry(work, entries)
    return None if first is None else MemberName(client=first.client, name=first.member)


class ReadsEachWork(Protocol):
    """What reading one work, or each in turn, needs of a `WorkList`."""

    def works(self) -> Sequence[str]: ...

    def entries(self, work: str) -> Sequence[Entry]: ...

    def opening(self, work: str) -> Entry | None: ...


def read_each[T](
    works: ReadsEachWork, gist: Gist[T], named: Callable[[str], bool] | None = None
) -> dict[str, T | UnreadWork]:
    """`WorkList.gists`, for a list that keeps nothing: it reads each work's entries."""
    found: dict[str, T | UnreadWork] = {}
    for work in sorted(works.works()):
        if named is None or named(work):
            entries = read_work(works, work)
            if not isinstance(entries, UnreadWork):
                found[work] = gist_of(gist, work, entries)
            else:
                found[work] = entries
    return found


def gist_of[T](gist: Gist[T], work: str, entries: Sequence[Entry]) -> T | UnreadWork:
    """The work's gist, or the work as unread when working it out raised, so one work holds back
    only what it's about, and no other member's."""
    try:
        return gist.of(work, entries)
    except Exception as error:
        # Not swallowed: logged, and given back for the caller to hold back whom it's about.
        kind = type(error).__name__
        LOG.error("a work's gist couldn't be worked out", gist=gist.name, work=work, error=kind)
        unread = UnreadableEntryError(f"{gist.name} can't be worked out: {kind}")
    openings = [entry for entry in entries if isinstance(entry, OPENINGS)]
    return UnreadWork(work, unread, openings[0] if len(openings) == 1 else None)


def read_work(works: ReadsEachWork, work: str) -> tuple[Entry, ...] | UnreadWork:
    """The work's entries, or the work as unread. Raises on what isn't about this work alone."""
    try:
        return tuple(works.entries(work))
    except UnreadableEntryError as error:
        # Not swallowed: logged, and given back for the caller to hold back whom it's about.
        LOG.error("a work's entries couldn't be read", work=work, error=type(error).__name__)
        unread = error
    try:
        opening = works.opening(work)
    except UnreadableEntryError:
        # Not swallowed: the work is given back as anyone's, and was logged above.
        opening = None
    return UnreadWork(work, unread, opening)


def unread_reason(unread: Sequence[UnreadWork]) -> str:
    """Why couldn't check, naming the works that can't be read: all one member's, all one secret's,
    or all anyone's."""
    named = ", ".join(each.work for each in unread[:MOST_NAMED])
    more = len(unread) - MOST_NAMED
    whose = ", nor whose it is" if any(each.is_anyones for each in unread) else ""
    return f"the record can't be read of {named}{f', and {more} more' if more > 0 else ''}{whose}"
