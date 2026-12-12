"""Whether the client's cancel may be added, from what the record holds (HQ decision D-156): a
cancel at Watch and report is of held work only, in the round of a kept `Held` at its work, with no
kept `Lifted` there in that round. A cancel at an earlier stage is the client's act's check, not the
record's (`sds.orchestrator.cancelling`); `Cancelled` itself refuses one at Release."""

from collections.abc import Iterable

from sds.orchestrator.entries import Cancelled, Entry, Held, Lifted
from sds.orchestrator.stages import Stage

NOT_HELD = (
    "a cancel at Watch and report is of held work, in the round of its hold, before the Warden's "
    "lift there"
)


def refusal_of_cancelled(kept: Iterable[Entry], cancelled: Cancelled) -> str | None:
    """Why it's refused, without repeating what it holds."""
    if cancelled.stage is not Stage.WATCH_AND_REPORT:
        return None
    place = (cancelled.work, cancelled.stage, cancelled.round)
    here = {type(entry) for entry in kept if (entry.work, entry.stage, entry.round) == place}
    return None if Held in here and Lifted not in here else NOT_HELD
