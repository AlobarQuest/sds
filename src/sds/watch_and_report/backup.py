"""Watch and report, for a backup of the member's databases (house rule 5): a line naming each
database backed up, with its time and size, as Release's replies in this round give them.

It makes no call: what it reports is in the record already (`release.backup.backed_up_in_round`).
When Release's line in this round is done, and the work hasn't ended, its done line names each
database backed up, the time its dump began, and its size in bytes. Work that ended, or whose
Release didn't finish in this round, reports nothing, and its line says nothing was needed, and why.
"""

from typing import Final

from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.release.backup import backed_up_in_round

ENDED_LINE: Final = "the work ended, so no backup is reported"
NOT_BACKED_UP_LINE: Final = (
    "Release didn't back up the databases in this round, so no backup is reported"
)


def watch_a_backup(given: Given) -> Returned:
    if given.ended:
        return Returned(Outcome.NOTHING_NEEDED, ENDED_LINE)
    if not _backed_up(given):
        return Returned(Outcome.NOTHING_NEEDED, NOT_BACKED_UP_LINE)
    each = (
        f"the database {backup.resource} at {backup.time.isoformat()}, {backup.size} bytes"
        for backup in backed_up_in_round(given)
    )
    return Returned(Outcome.DONE, f"backed up: {'; '.join(each)}")


def _backed_up(given: Given) -> bool:
    return any(
        isinstance(entry, StageLine)
        and (entry.stage, entry.round, entry.outcome) == (Stage.RELEASE, given.round, Outcome.DONE)
        for entry in given.entries
    )
