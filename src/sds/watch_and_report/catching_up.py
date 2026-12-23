"""Whether a member's default branch is still behind a rollback: the app is back on the commit
before the merge, the work is held, and the default branch doesn't hold the revert yet (D-154). The
one home of that reading, for the client's page, the wait of the member's other work at Release
(`sds.orchestrator.beside_a_rollback`), and the lift of the hold.

It lasts until the branch holds the revert or the Warden lifts the hold. The Warden's close and the
client's cancel don't end it, since neither is a lift (rule 36, D-156), even though SDS asks no more
of the rollback after a close (`Place.rolling_back`), so that only the lift ends it then.
"""

from collections.abc import Sequence

from sds.orchestrator.entries import Entry
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Given
from sds.watch_and_report.revert import stands


def catching_up(place: Place, entries: Sequence[Entry]) -> str | None:
    """The commit the app runs while the default branch is behind; None when it isn't: no hold with
    a rollback stands where the work does, or the branch holds the revert."""
    held = place.held_unlifted
    if held is None or held.commit is None:
        return None
    given = Given(work=place.work, stage=place.stage, round=place.round, entries=tuple(entries))
    return None if stands(given).followed is True else held.commit
