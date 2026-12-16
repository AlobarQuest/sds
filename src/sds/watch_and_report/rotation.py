"""Watch and report, for a rotation of one of SDS's own secrets: Change Manager stayed healthy,
then the temporary secret is deleted (the Warden, 2026-12-03, "A rotation changes the credential in
place").

When Release's line in this round is done and the work hasn't ended, the stage first asks the secret
store module to read Change Manager's health again; the conveyor holds that call until the set time
from the work's arrival here has passed. Healthy, it asks the module to delete the temporary secret,
which now holds the old value, naming it as what the call may delete before it does (rule 25). Not
healthy gives the work out as stuck on that reply, with the temporary secret kept, so the Warden
can put the old value back. Work that ended, or whose switch didn't happen in this round, has no
health read: its temporary secret, when Make made one, is deleted. A refused delete gives the work
out as stuck. With no temporary secret, nothing was needed. Couldn't check is asked again, and
never passed.
"""

from sds.identity_and_secrets.rotation_call import Outcome as StepOutcome
from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.rotation_record import temporary_made
from sds.identity_and_secrets.rotation_steps import asked
from sds.orchestrator.entries import Outcome, SecretToRotate, StageLine
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage


def watch_a_rotation(given: Given, rotation: SecretToRotate) -> Returned:
    secret = rotation.secret
    temporary = temporary_made(given.work, given.entries)
    if temporary is None:
        return Returned(Outcome.NOTHING_NEEDED, "Make made no temporary secret, so none is deleted")
    said = []
    if _switched(given) and not given.ended:
        confirmed = asked(given, Step.CONFIRM, secret, temporary)
        if isinstance(confirmed, Returned):
            return confirmed
        if confirmed.answer.outcome is not StepOutcome.DONE:
            return Returned(
                Outcome.STUCK,
                "Change Manager isn't healthy after the switch, so the work is stuck at Watch and"
                " report, and the temporary secret keeps the old value",
                stuck_on=confirmed.call_name,
            )
        said.append("Change Manager stayed healthy after the switch")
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
    return Returned(Outcome.DONE, "; ".join(said))


def _switched(given: Given) -> bool:
    return any(
        isinstance(entry, StageLine)
        and (entry.stage, entry.round, entry.outcome) == (Stage.RELEASE, given.round, Outcome.DONE)
        for entry in given.entries
    )
