"""How the runner holds a lane: its name, which its failure's alert says, whether it only alerts
under the Warden's stop, so the stop doesn't hold it (rule 35), and what each of its runs looked at
whole. Adding an entry to the record is acting. So a lane is `only_alerts` when it never does, or
when it asks the stop itself right before it does, as house rule 4's does before each restart. The
exposed credentials' lane adds only that it told someone, which acts on nothing, so an exposure is
told whatever the stop.

A lane gives no report both when all is well and when it wasn't due, so its reports alone can't say
that a condition closed. A lane whose reports don't name everything it looked at keeps `looked`, the
subjects its last run looked at whole: a member, or None for what comes before any member, such as
the client's list of them. `SaysWhereItLooked` adds a `Looked` for each to the run's reports.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sds.instance.off_the_loop import Reports
from sds.record.member_entries import MemberName


@dataclass(frozen=True)
class Looked:
    """The run looked at `subject` whole: whatever it didn't report of it isn't open."""

    subject: MemberName | None


class KeepsLooked[R](Reports[R], Protocol):
    @property
    def looked(self) -> Collection[MemberName | None]: ...


class SaysWhereItLooked[R]:
    def __init__(self, lane: KeepsLooked[R]) -> None:
        self.lane = lane

    def report(self, now: datetime) -> tuple[R | Looked, ...]:
        reports = self.lane.report(now)
        return (*reports, *(Looked(subject) for subject in self.lane.looked))


@dataclass(frozen=True)
class NamedLane[R]:
    name: str
    reporter: Reports[R]
    only_alerts: bool = False
