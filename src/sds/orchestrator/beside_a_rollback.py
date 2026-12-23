"""Release beside a rollback (D-154; rule 21).

While a member's app runs the commit before a merge and its default branch still holds the merge, no
other work of that member is released: its candidate would be built on the failed release, or put it
live again. So before any act at Release, the conveyor reads the record, and the work waits while
another work of its member's is rolling back at Watch and report:

- from the rollback's first ask until the app is back, unless that work is stuck there, when the app
  still runs the failed release and a fix that moves forward may be what the Warden chooses;
- then until the default branch holds the revert (`sds.watch_and_report.catching_up`), stuck or not.

The Warden's close, or the lift of the hold, ends the wait. Each wait is under Release's time limit,
past which the alarm raises the work.
"""

from collections.abc import Sequence

from sds.orchestrator.entries import Entry
from sds.orchestrator.place import Place, first_entry, where_it_stands
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.record.work_list import WorkList
from sds.watch_and_report.catching_up import catching_up
from sds.watch_and_report.revert import rollback_asked


def why_it_waits_for_a_rollback(work: str, entries: Sequence[Entry], works: WorkList) -> str | None:
    """Why the work, at Release, waits, or None when it doesn't. The caller gives work that names
    its member. Raises when the record can't be read."""
    first = first_entry(work, entries)
    assert first is not None
    for other in sorted(works.works()):
        if other == work:
            continue
        theirs = tuple(works.entries(other))
        their_first = first_entry(other, theirs)
        if their_first is None or (their_first.client, their_first.member) != (
            first.client,
            first.member,
        ):
            continue
        place = where_it_stands(other, theirs)
        if place is not None and _rolls_back(place, theirs):
            return f"the work waits at Release while {other}, of its member, is rolled back"
    return None


def _rolls_back(place: Place, entries: tuple[Entry, ...]) -> bool:
    if place.stage is not Stage.WATCH_AND_REPORT:
        return False
    if place.held is not None:
        return catching_up(place, entries) is not None
    if place.ended is not None or place.stuck is not None or place.stopped is not None:
        return False
    return rollback_asked(Given(place.work, place.stage, place.round, entries))
