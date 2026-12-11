"""Whether Release deployed this round's merged commit: the one home of that fact (build quality 1).

Release deployed it when, in the round, a call of Release's to the running-commit module comes
before Release's done line. Release makes that call only after the deploy started, and gives its
done line for an app that deploys only once that read reported the candidate's commit
(`sds.release.deploy`). A read recorded after the done line isn't Release's path, so it isn't a
deploy. It's read from the record alone, in the record's order.
"""

from collections.abc import Sequence

from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Entry, Outcome, StageLine
from sds.orchestrator.stages import Stage


def deployed_in_round(entries: Sequence[Entry], work: str, round: int) -> bool:
    """Whether Release deployed `work`'s merged commit in `round`."""
    here = [
        entry
        for entry in entries
        if (entry.work, entry.stage, entry.round) == (work, Stage.RELEASE, round)
    ]
    done = next(
        (
            n
            for n, entry in enumerate(here)
            if isinstance(entry, StageLine) and entry.outcome is Outcome.DONE
        ),
        None,
    )
    if done is None:
        return False
    return any(_a_read(entry) for entry in here[:done])


def _a_read(entry: Entry) -> bool:
    return (
        isinstance(entry, Called)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == running_commit.MODULE
    )
