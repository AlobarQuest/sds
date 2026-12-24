"""Release beside a rollback (D-154; rule 21).

While a member's app runs the commit before a merge and its default branch still holds the merge, no
other work of that member is released: its candidate would be built on the failed release, or put it
live again. So before any act at Release, the conveyor reads the record, and the work waits while
another work of its member's is rolling back at Watch and report:

- from the rollback's first ask until the app is back, unless that work is stuck there, when the app
  still runs the failed release and a fix that moves forward may be what the Warden chooses;
- then until the default branch holds the revert (`sds.watch_and_report.catching_up`), stuck or not.

Until the app is back, the Warden's close ends the wait. Once the work is held, only the branch or
the Warden's lift of the hold does: a close or a cancel isn't a lift (rule 36, D-156), and the next
release would put the held change live. The lift is how the Warden chooses a fix that moves forward
(rule 9). It's taken wherever the branch is once the work is closed or cancelled
(`sds.orchestrator.lift_the_hold`), so there's always a way out, and the reason says it. Each wait
is under Release's time limit, past which the alarm raises the work with that reason.

A restart releases nothing: it starts the app again on the commit it's pinned to. So it doesn't wait
here, and a held or stuck rollback never keeps a down app down. It waits only while the rollback is
acting (`sds.orchestrator.beside_a_restart`). A release waits here for longer than that bound, since
past it the app may still run the failed release that the new one would be built on.

Work that can't be read may be rolling back. It holds back its own member's releases, and, when it
can't be said whose it is, every member's: couldn't check is never a lift of a hold (D-156). No
other member's work waits for it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from sds.orchestrator.entries import Entry
from sds.orchestrator.place import Place, where_it_stands
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.record.member_entries import MemberName
from sds.record.work_list import Gist, UnreadWork, WorkList, member_of
from sds.watch_and_report.catching_up import catching_up
from sds.watch_and_report.revert import rollback_asked


@dataclass(frozen=True)
class _RollsBack:
    """A work's member, and why a release of the member's other work waits for it, or None when it
    doesn't. Work that has ended, closed or cancelled, still holds one back while its hold stands
    and the branch is behind."""

    member: MemberName | None
    why: str | None


def _rolls_back(work: str, entries: Sequence[Entry]) -> _RollsBack:
    member, place = member_of(work, entries), where_it_stands(work, entries)
    if place is None:
        return _RollsBack(member, None)
    waits = f"the work waits at Release while {work}, of its member, is rolled back"
    if catching_up(place, entries) is not None:
        return _RollsBack(member, f"{waits}: the wait ends {_what_ends_it(place)}")
    return _RollsBack(member, waits if _goes_back(place, tuple(entries)) else None)


ROLLS_BACK: Final = Gist("whether a work is rolled back", _rolls_back)


def why_it_waits_for_a_rollback(work: str, entries: Sequence[Entry], works: WorkList) -> str | None:
    """Why the work, at Release, waits, or None when it doesn't. The caller gives work that names
    its member and isn't a restart. Raises when the record can't be read."""
    member = member_of(work, entries)
    assert member is not None
    for other, theirs in works.gists(ROLLS_BACK).items():
        if other == work:
            continue
        if isinstance(theirs, UnreadWork):
            if theirs.may_be_of(member):
                return f"the work waits at Release while {other} can't be read"
        elif theirs.member == member and theirs.why is not None:
            return theirs.why
    return None


def _what_ends_it(place: Place) -> str:
    """What ends the wait beside held work whose default branch is behind."""
    lift = f"once the Warden lifts the hold on {place.work}"
    if not place.rolling_back:
        return lift
    either = f"once the default branch holds the revert, or {lift}"
    if place.ended is not None:
        return either
    return f"{either}, which needs that work closed or cancelled first"


def _goes_back(place: Place, entries: tuple[Entry, ...]) -> bool:
    """Whether the rollback was asked and the app isn't back yet."""
    if place.stage is not Stage.WATCH_AND_REPORT or place.held is not None:
        return False
    if place.ended is not None or place.stuck is not None or place.stopped is not None:
        return False
    return rollback_asked(Given(place.work, place.stage, place.round, entries))
