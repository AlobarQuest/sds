"""Watch and report, for a rotation of one of SDS's own secrets: what uses the secret stayed
healthy, then the temporary secret is deleted (the Warden, 2026-12-03, "A rotation changes the
credential in place").

When Release's line in this round is done and the work hasn't ended, the stage first asks the secret
store module whether what uses the secret is still healthy: Change Manager's health, or whether the
record still opens. The conveyor holds that call until the set time from the work's arrival here has
passed. Healthy, it asks the module to delete the temporary secret, naming it as what the call may
delete before it does (rule 25), and then the old value's copy that Release kept, named the same
way. Not healthy gives the work out as stuck on that reply, with the temporary secret kept. Work
that ended, or whose switch didn't happen in this round, has no health read: its temporary secret,
when Make made one, is deleted, unless the last switch didn't say whether the old value is back
(`NOT_PUT_BACK`, or no answer): then the new value may be the live one, the temporary secret is its
only other copy, and the line says it's kept, for the Warden. A refused delete gives the work out as
stuck. With no temporary secret, nothing was needed. Couldn't check is asked again, and never
passed.
"""

from sds.identity_and_secrets.rotation_call import Outcome as StepOutcome
from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.rotation_record import (
    kept_made,
    switch_left_unsure,
    temporary_made,
)
from sds.identity_and_secrets.rotation_steps import asked
from sds.identity_and_secrets.rotation_words import words_of
from sds.orchestrator.entries import Outcome, SecretToRotate, StageLine
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage


def watch_a_rotation(given: Given, rotation: SecretToRotate) -> Returned:
    secret, words = rotation.secret, words_of(rotation.secret)
    temporary = temporary_made(given.work, given.entries)
    if temporary is None:
        return Returned(Outcome.NOTHING_NEEDED, "Make made no temporary secret, so none is deleted")
    said = []
    switched = _switched(given) and not given.ended
    if not switched and switch_left_unsure(given.work, given.entries):
        return Returned(
            Outcome.DONE,
            f"temporary secret {temporary} is kept, not deleted: the last switch didn't say whether"
            f" the old value is back, so it may be the only other copy of {words.may_be_live}",
        )
    if switched:
        confirmed = asked(given, Step.CONFIRM, secret, temporary)
        if isinstance(confirmed, Returned):
            return confirmed
        if confirmed.answer.outcome is not StepOutcome.DONE:
            return Returned(
                Outcome.STUCK,
                f"{words.not_healthy}, so the work is stuck at Watch and report, and"
                f" temporary secret {temporary} is kept",
                stuck_on=confirmed.call_name,
            )
        said.append(words.stayed)
    deleted = asked(given, Step.DELETE, secret, temporary)
    if isinstance(deleted, Returned):
        return deleted
    if deleted.answer.outcome is not StepOutcome.DONE:
        return Returned(
            Outcome.STUCK,
            f"the store refused to delete temporary secret {temporary}",
            stuck_on=deleted.call_name,
        )
    said.append(f"temporary secret {temporary} is deleted")
    copy = _copy_deleted(given, secret)
    if isinstance(copy, Returned):
        return copy
    return Returned(Outcome.DONE, "; ".join((*said, *copy)))


def _copy_deleted(given: Given, secret: str) -> Returned | tuple[str, ...]:
    """The delete of the old value's copy Release kept: what the line says of it, or what to give
    back until it's deleted."""
    kept = kept_made(given.work, given.entries)
    if kept is None:
        return ()
    copy = asked(given, Step.DELETE_KEPT, secret, kept)
    if isinstance(copy, Returned):
        return copy
    if copy.answer.outcome is not StepOutcome.DONE:
        return Returned(
            Outcome.STUCK,
            f"the store refused to delete the old value's copy {kept}",
            stuck_on=copy.call_name,
        )
    return (f"the old value's copy {kept} is deleted",)


def _switched(given: Given) -> bool:
    return any(
        isinstance(entry, StageLine)
        and (entry.stage, entry.round, entry.outcome) == (Stage.RELEASE, given.round, Outcome.DONE)
        for entry in given.entries
    )
