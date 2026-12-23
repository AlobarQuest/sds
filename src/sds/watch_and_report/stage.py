"""Watch and report's stage: the round branches deleted, and, for an app Release deployed, the
running commit read again and then the app's health read.

The stage gives back one call a run: first each round branch's delete (`branches`), then the
running-commit read (`read_again`), and, once that read confirms the merged commit, the health read
(`health_after`), and after a failed health read for an app that wasn't failing before the merge, or
one SDS couldn't say was once the Warden has retried the health read (D-157 A), the rollback: the
app back on the commit before the merge (`app_back`), then the default branch after it (`revert`).
Its done line comes only when all are done, naming each branch and what happened to it, and, for an
app Release deployed, that the app still reports the merged commit and that it answers its health
check. A failed health read never gives a done line (rule 9): once the app reports the commit before
the merge, the stage gives back held, with the hold, which the conveyor records (rule 36), and goes
on with the default branch; for a candidate whose statement changed a setting, the failed read gives
back held at once, with nothing rolled back (D-154 addition 3). A step of the rollback that's
refused, fails, or can't be checked gives the work out as stuck on the reply that holds why (D-154
addition 2, D-158, D-162); a failed health read with no rollback asked raises by name. Ended work
has no read (D-152), so its line names the branches alone. Work that names no round branch and has
no read gets "nothing was needed", with its reason (rule 6): for ended work whose app Release
deployed, that it ended, so the app isn't read again. The module's couldn't check after the tries,
and a reply that can't be read, raise by name, so the work stays at Watch and report.

A restart of a member's app (house rule 4) has its own read after the set time (`restart`). A backup
of a member's databases (house rule 5) has its own line, from Release's replies (`backup`).
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.identity_and_secrets.rotation_steps import the_rotation
from sds.orchestrator.entries import Outcome
from sds.orchestrator.place import backup_of, restart_of
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.release.deployed import deployed_in_round
from sds.watch_and_report.backup import watch_a_backup
from sds.watch_and_report.branches import deleted
from sds.watch_and_report.health_after import health_after
from sds.watch_and_report.read_again import deploys, read_again
from sds.watch_and_report.restart import watch_a_restart
from sds.watch_and_report.rotation import watch_a_rotation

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
        rotation = the_rotation(given)
        if rotation is not None:
            return watch_a_rotation(given, rotation)
        if restart_of(given.work, given.entries) is not None:
            return watch_a_restart(given)
        if backup_of(given.work, given.entries) is not None:
            return watch_a_backup(given)
        branches = deleted(given)
        if isinstance(branches, Returned):
            return branches
        read = read_again(given)
        if isinstance(read, Returned):
            return read
        if read is None:
            said = branches
        else:
            health = health_after(given, deploys(given))
            if isinstance(health, Returned):
                return health
            said = (*branches, read, health)
        if not said:
            return Returned(Outcome.NOTHING_NEEDED, _nothing_needed(given))
        return Returned(Outcome.DONE, "; ".join(said))


def _nothing_needed(given: Given) -> str:
    """Why nothing was needed: an app Release deployed that isn't read again, since the work ended,
    or no app to read."""
    if given.ended and deployed_in_round(given.entries, given.work, given.round):
        return ENDED_LINE
    return NOTHING_LINE
