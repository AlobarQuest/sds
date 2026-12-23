"""What the record gives for reading every work it holds, and how one that can't be read is told
apart from the rest. The "read the record" path uses it, and so do the lanes, the waits at Release,
and the read of held updates.

One entry that can't be read makes its whole work unreadable, never the record. `read_work` gives
such a work as an `UnreadWork`, whose member comes from its opening entry, read alone, so a reader
can hold back that member and go on for the others. Work whose opening can't be read either, or
doesn't say, may be anyone's (`is_anyones`). A secret's rotation names no member, so it's no
member's, and nor is an exposure's notice or the record's own backups. Any other error, such as
a database that doesn't answer, says nothing about one work, so it's raised on.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Protocol

import structlog

from sds.orchestrator.entries import Entry, SecretToRotate
from sds.orchestrator.exposures import is_an_exposure
from sds.orchestrator.place import first_entry
from sds.record.errors import UnreadableEntryError
from sds.record.member_entries import MemberName
from sds.record.record_backups import is_the_records_backups

LOG = structlog.get_logger(__name__)

# The most works a reason names, so that it stays short.
MOST_NAMED: Final = 3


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


@dataclass(frozen=True)
class UnreadWork:
    """A work whose entries can't all be read, why, and its opening entry when that can be."""

    work: str
    error: UnreadableEntryError
    opening: Entry | None

    @property
    def member(self) -> MemberName | None:
        """The member the work is about, or None when it can't be said."""
        first = None if self.opening is None else first_entry(self.work, (self.opening,))
        return None if first is None else MemberName(client=first.client, name=first.member)

    @property
    def is_anyones(self) -> bool:
        """Whether it can't be said whose the work is, so it may be any member's, or a rotation. An
        exposure's notice and the record's own backups are neither, and their names say so."""
        if is_an_exposure(self.work) or is_the_records_backups(self.work):
            return False
        return self.member is None and not isinstance(self.opening, SecretToRotate)

    def may_be_of(self, member: MemberName) -> bool:
        return self.member == member or self.is_anyones


def read_work(works: WorkList, work: str) -> tuple[Entry, ...] | UnreadWork:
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
