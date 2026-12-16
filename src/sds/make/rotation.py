"""Make, for a rotation of one of SDS's own secrets: the new value, in a temporary secret
(the Warden, 2026-12-03, "A rotation changes the credential in place").

The stage asks the secret store module to make the new value (`rotation_steps`), which holds it in
the work's temporary secret, in SDS's own project for the client; nothing live changes. Once the
module replies done, the stage gives back what it made: a candidate whose statement is the one
secret, resting on that reply, which holds the temporary secret's ID (rule 27). Then its done line
names the temporary secret. The store's refusal gives the work out as stuck on that reply, so it
comes to the Warden; couldn't check is asked again, and never made.
"""

from sds.identity_and_secrets.rotation_call import Outcome as StepOutcome
from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.rotation_record import temporary_made
from sds.identity_and_secrets.rotation_steps import asked
from sds.make.candidate import Candidate
from sds.orchestrator.entries import Outcome, SecretToRotate
from sds.orchestrator.place import round_candidate
from sds.orchestrator.stage_contract import Given, Making, Returned
from sds.propose.what_it_may_touch import ItemKind


def made_for_a_rotation(secret: str) -> Candidate:
    """The candidate a rotation's Make gives: its statement is the one secret."""
    return Candidate(statement=((ItemKind.SECRET, secret),))


def make_a_rotation(given: Given, rotation: SecretToRotate) -> Returned:
    secret = rotation.secret
    if round_candidate(given.entries, given.round) is not None:
        temporary = temporary_made(given.work, given.entries)
        return Returned(
            Outcome.DONE,
            f"the new value of {secret} is in temporary secret {temporary}; nothing live changed",
        )
    reply = asked(given, Step.MAKE, secret)
    if isinstance(reply, Returned):
        return reply
    if reply.answer.outcome is not StepOutcome.DONE:
        return Returned(
            Outcome.STUCK,
            "the store refused the temporary secret, so the work is stuck at Make",
            stuck_on=reply.call_name,
        )
    made = Making(reply.call_name, made_for_a_rotation(secret))
    return Returned(Outcome.MADE, "the new value is in a temporary secret", made=made)
