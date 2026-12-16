"""Verify, for a rotation of one of SDS's own secrets: what can be checked before the switch
(the Warden, 2026-12-03, "A rotation changes the credential in place").

The candidate must be the approved rotation: no commit, and a statement that's the one secret the
approved version may touch; anything else fails. Then the stage asks the secret store module to
check that SDS can change the secret, that the store holds both values, and that the instance takes
the new value beside the old (`rotation_steps`). Done is SDS's own check, the acceptance for this
work (rule 10); failed fails the round, naming why, and the work goes round again under rule 37's
budget. Couldn't check is asked again, and never passed.
"""

from typing import Final

from sds.identity_and_secrets.rotation_call import Outcome as StepOutcome
from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.rotation_record import temporary_made
from sds.identity_and_secrets.rotation_steps import asked
from sds.make.rotation import made_for_a_rotation
from sds.orchestrator import this_round
from sds.orchestrator.entries import Outcome, SecretToRotate
from sds.orchestrator.place import proposed_here
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage

NOT_THE_ROTATION: Final = "the candidate isn't the approved rotation of the secret"


def verify_a_rotation(given: Given, rotation: SecretToRotate) -> Returned:
    candidate = this_round.candidate(given)
    if candidate is None:
        return Returned(
            Outcome.NOTHING_NEEDED,
            f"Make made nothing in round {given.round}, so nothing was checked",
        )
    secret = rotation.secret
    approved = proposed_here(given.entries, Stage.PROPOSE, 1)
    expected = made_for_a_rotation(secret)
    if (
        approved is None
        or candidate != expected
        or not all(approved.version.may_touch.covers(*item) for item in candidate.statement)
    ):
        return Returned(Outcome.FAILED, NOT_THE_ROTATION)
    temporary = temporary_made(given.work, given.entries)
    if temporary is None:
        return Returned(Outcome.FAILED, "Make's reply names no temporary secret")
    reply = asked(given, Step.CHECK, secret, temporary)
    if isinstance(reply, Returned):
        return reply
    if reply.answer.outcome is StepOutcome.DONE:
        return Returned(
            Outcome.DONE,
            f"SDS can change {secret}, the store holds both values, and the instance takes the new"
            " one beside the old",
        )
    assert reply.answer.why is not None
    return Returned(Outcome.FAILED, f"the switch can't go ahead: {reply.answer.why.value}")
