"""The work as SDS names it outside the record: its id and the time its first entry was added, in
UTC (rule 28's deletion; D-141).

The Warden can delete a work's rows (rule 28), and a work can then arrive again under the same id.
Every name SDS builds from a work for something outside the record, a launch, a backup's, a
migration run's, or a restart's ask id, and a round's branch, takes a `WorkName`, so an answer to
the old work is never read as the new one's. The same work gives the same name each time, so
asking again names the same thing (rule 21). Each of those names is a fingerprint of it, or is the
landlord's, never the text itself in a branch, so the `:` in the time is never in a branch's name.
"""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import NewType, Protocol

WorkName = NewType("WorkName", str)


class _Kept(Protocol):
    @property
    def work(self) -> str: ...

    @property
    def at(self) -> datetime: ...


def work_name(work: str, started: datetime) -> WorkName:
    """The work `work`, whose first entry was added at `started`, as SDS names it outside."""
    return WorkName(f"{work}@{started.astimezone(UTC).isoformat()}")


def work_name_in(work: str, entries: Iterable[_Kept]) -> WorkName:
    """The work's name outside, from `entries` in the order they were added: the time of the first
    of them that is the work's own. Entries with none of its own raise `ValueError`."""
    first = next((entry for entry in entries if entry.work == work), None)
    if first is None:
        raise ValueError("the entries hold none of the work's own, to name it by")
    return work_name(work, first.at)
