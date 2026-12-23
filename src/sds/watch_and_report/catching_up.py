"""Whether a member's default branch still catches up with a rollback: the app is back on the commit
before the merge, the work is held, and the default branch doesn't hold the revert yet (D-154). The
one home of that reading, for the client's page, the wait of the member's other work at Release
(`sds.orchestrator.beside_a_rollback`), and the lift of the hold.
"""

from collections.abc import Sequence

from sds.orchestrator.entries import Entry
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Given
from sds.watch_and_report.revert import stands


def catching_up(place: Place, entries: Sequence[Entry]) -> str | None:
    """The commit the app runs while the default branch catches up; None when it doesn't: the work
    isn't rolling back where it stands, or the branch holds the revert."""
    held = place.held
    if held is None or not place.rolling_back:
        return None
    given = Given(work=place.work, stage=place.stage, round=place.round, entries=tuple(entries))
    return None if stands(given).followed is True else held.commit
