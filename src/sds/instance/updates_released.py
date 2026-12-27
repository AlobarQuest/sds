"""Whether a work was an update of one of a member's dependencies that Release put live and that
stayed: what says that the member's first update is done (`sds.instance.onboarding_judged`).

A work is an update when a proposal version of it names a dependency. It counts when Release has its
done line in the round where the work stands, Watch and report finished there, and the change isn't
held: one that broke the app never successfully rolled out (rule 9), whether or not it was rolled
back.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from sds.orchestrator.entries import Entry, Outcome, Proposed, StageLine
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.record.work_list import Gist, member_of


@dataclass(frozen=True)
class Update:
    """Whose update the work is, and whether it was released and stayed."""

    member: MemberName | None
    is_released: bool


def _update(work: str, entries: Sequence[Entry]) -> Update | None:
    """The work's update, or None for work that isn't one."""
    if not any(isinstance(each, Proposed) and each.version.dependency for each in entries):
        return None
    member, place = member_of(work, entries), where_it_stands(work, entries)
    if place is None or not place.finished or place.held is not None:
        return Update(member, is_released=False)
    released = {
        each.round
        for each in entries
        if isinstance(each, StageLine)
        and (each.stage, each.outcome) == (Stage.RELEASE, Outcome.DONE)
    }
    return Update(member, is_released=place.round in released)


UPDATES: Final = Gist("an update that was released", _update)
