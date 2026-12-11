"""Watch and report's stage: the round branches deleted, and, for an app Release deployed, the
running commit read again.

The stage gives back one call a run: first each round branch's delete (`branches`), then the read
(`read_again`). Its done line comes only when both are done, naming each branch and what happened
to it, and, for an app Release deployed, that the app still reports the merged commit. Work that
names no round branch and has no read gets "nothing was needed", with its reason (rule 6). The
module's couldn't check after the tries, and a reply that can't be read, raise by name, so the work
stays at Watch and report; the stage never gives back stuck.
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.watch_and_report.branches import deleted
from sds.watch_and_report.read_again import read_again

NOTHING_LINE: Final = (
    "the work names no round branch to delete, and Release deployed no app to read again"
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
            return Returned(Outcome.NOTHING_NEEDED, NOTHING_LINE)
        return Returned(Outcome.DONE, "; ".join(said))
