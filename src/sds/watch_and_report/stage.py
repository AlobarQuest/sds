"""Watch and report's stage: the round branches deleted, and, for an app Release deployed, the
running commit read again.

The stage gives back one call a run: first each round branch's delete (`branches`), then the read
(`read_again`). Its done line comes only when both are done, naming each branch and what happened
to it, and, for an app Release deployed, that the app still reports the merged commit. Ended work
has no read (D-152), so its line names the branches alone. Work that names no round branch and has
no read gets "nothing was needed", with its reason (rule 6): for ended work whose app Release
deployed, that it ended, so the app isn't read again. The module's couldn't check after the tries,
and a reply that can't be read, raise by name, so the work stays at Watch and report; the stage
never gives back stuck.
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.release.deployed import deployed_in_round
from sds.watch_and_report.branches import deleted
from sds.watch_and_report.read_again import read_again

NOTHING_LINE: Final = (
    "the work names no round branch to delete, and Release deployed no app to read again"
)
ENDED_LINE: Final = (
    "the work names no round branch to delete, and it ended, so the app Release deployed isn't read"
    " again"
)


@dataclass(frozen=True, kw_only=True)
class WatchAndReportStage:
    stage: ClassVar[Stage] = Stage.WATCH_AND_REPORT

    def run(self, given: Given) -> Returned:
        branches = deleted(given)
        if isinstance(branches, Returned):
            return branches
        read = read_again(given)
        if isinstance(read, Returned):
            return read
        said = branches if read is None else (*branches, read)
        if not said:
            return Returned(Outcome.NOTHING_NEEDED, _nothing_needed(given))
        return Returned(Outcome.DONE, "; ".join(said))


def _nothing_needed(given: Given) -> str:
    """Why nothing was needed: an app Release deployed that isn't read again, since the work ended,
    or no app to read."""
    if given.ended and deployed_in_round(given.entries, given.work, given.round):
        return ENDED_LINE
    return NOTHING_LINE
