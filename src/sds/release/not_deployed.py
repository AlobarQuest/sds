"""Whether a closed work's record says it was merged but not deployed (HQ decisions D-143, D-145,
D-147).

It's true when the Warden closed the work at Release, a reply to Release's write in the close's
round put the candidate on the default branch, and Release has no done line in that round. It's
read from the record each time, never stored: the merge's reply and the `Closed` entry already hold
both facts (build quality 1). The close moves the work on to Watch and report (D-148), so the write
is read at the close's stage and round, wherever the work stands now.

The write is read as Release reads it, by `sds.release.stage.merged_in_this_round` and Release's
stage itself, on the record as it stood before each of the Warden's retries in the round, and as
it stands. Each retry gives the write a new name, so this reads a merge answered under any of them.

None is couldn't check, never false (build quality 2): a reply Release can't read, one a person
gave, the module's own couldn't check, and a record Release can't judge each give it. A merge any
one read finds wins over a read that couldn't check, since it landed either way.

Which settings Release set and didn't deploy is read beside it, in
`sds.release.settings_not_deployed` (D-160), by every reader of this one.
"""

from collections.abc import Sequence
from dataclasses import replace

from sds.orchestrator import this_round
from sds.orchestrator.entries import Entry, Outcome, Retried, StageLine
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Given, given_to_a_stage
from sds.orchestrator.stages import Stage
from sds.release.calls import ActedOnError, CouldntCheckError, NotByTheModuleError
from sds.release.stage import (
    PUT,
    BrokenGuaranteeError,
    NotAcceptedError,
    NotReleasableError,
    ReleaseStage,
    merged_in_this_round,
)

# What Release's read of its write raises when SDS can't judge whether the write landed.
_CANT_JUDGE = (
    NotAcceptedError,
    NotReleasableError,
    this_round.MakesLineError,
    NotByTheModuleError,
    CouldntCheckError,
    ActedOnError,
)


def merged_but_not_deployed(place: Place, entries: Sequence[Entry]) -> bool | None:
    """`entries` are the record of `place`'s work. None: couldn't check."""
    closed = place.closed
    if closed is None or closed.stage is not Stage.RELEASE:
        return False
    return merged_but_not_deployed_at(place, entries, closed.round)


def merged_but_not_deployed_at(place: Place, entries: Sequence[Entry], round: int) -> bool | None:
    """Whether a reply to Release's write in `round` put the candidate on the default branch, with
    no done line from Release in that round. The Warden's close reads it as its stage's account
    before the close is in the record (`sds.orchestrator.stage_account`). None: couldn't check."""
    if done_in_round(entries, round):
        return False
    at_release = replace(place, stage=Stage.RELEASE, round=round)
    reads = [
        _merged(given_to_a_stage(at_release, before)) for before in _before_each_retry(entries)
    ]
    if True in reads:
        return True
    return None if None in reads else False


def done_in_round(entries: Sequence[Entry], round: int) -> bool:
    return any(
        isinstance(entry, StageLine)
        and (entry.stage, entry.round, entry.outcome) == (Stage.RELEASE, round, Outcome.DONE)
        for entry in entries
    )


def _before_each_retry(entries: Sequence[Entry]) -> list[Sequence[Entry]]:
    """The record as it stood before each of the Warden's retries at Release, and as it stands. The
    record is only added to (rule 28), so each is a record that was."""
    cuts = [n for n, entry in enumerate(entries) if _a_retry_at_release(entry)]
    return [entries[:cut] for cut in [*cuts, len(entries)]]


def _a_retry_at_release(entry: Entry) -> bool:
    return isinstance(entry, Retried) and entry.stage is Stage.RELEASE


def _merged(given: Given) -> bool | None:
    """Whether this round's write landed, on `given`. False while no try of the write has a reply,
    and for a refusal. None when the latest try's reply is the module's own couldn't check, which
    Release would ask again, or SDS can't judge it."""
    try:
        if merged_in_this_round(given):
            return True
        if this_round.tries(given, this_round.after_retries(given, PUT)).replied is None:
            return False
        asked_again = ReleaseStage().run(given).outcome is Outcome.CALL
    except BrokenGuaranteeError:
        # Not swallowed: GitHub refused the write as off its base, so it didn't land.
        return False
    except _CANT_JUDGE:
        # Not swallowed: SDS can't judge the write, which is couldn't check, by None.
        return None
    return None if asked_again else False
