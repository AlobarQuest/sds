"""Release, for a rotation of one of SDS's own secrets: the switch, checked at once (rule 16;
the Warden, 2026-12-03, "A rotation changes the credential in place").

It runs only on SDS's own check's acceptance in this round, after Verify's done line and with Make's
candidate (rule 10, 27); otherwise it raises by name. It first asks the secret store module to keep
a copy of the old value, whose done reply names the swap in the record, with the copy and the old
and new values' fingerprints, before the swap writes anything; a keep that isn't done gives the work
out as stuck on that reply. Then it asks the module to switch (`rotation_steps`), naming the copy
and the old value's fingerprint, so a switch asked again after the instance stopped mid-swap
finishes it: the module places the new value in Change Manager through the landlord, checks at once
that Change Manager is healthy, that the new value opens the instance's paths, and that the old one
is refused, and only then swaps the store's two values, so the secret holds the new value and the
temporary secret the old. Done gives the done line. A check that didn't pass, or a place the
landlord refused, gives a failed line with the fact that the old value is back, and the work goes
round again under rule 37's budget (house rule 6). An old value that couldn't be put back, or a
store that no longer holds both values, gives the work out as stuck on that reply, so it comes to
the Warden. Couldn't check is asked again, and never passed."""

from sds.identity_and_secrets.rotation_call import Outcome as StepOutcome
from sds.identity_and_secrets.rotation_call import Step, Why
from sds.identity_and_secrets.rotation_record import new_value_made, temporary_made
from sds.identity_and_secrets.rotation_steps import asked
from sds.identity_and_secrets.values import Fingerprint
from sds.orchestrator import this_round
from sds.orchestrator.entries import AcceptedByCheck, Outcome, SecretToRotate, StageLine
from sds.orchestrator.kind_of_work import WHY_RELEASE_FAILED, WhyReleaseFailed
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage


class NotReadyError(WorkSaysWhyError):
    """The rotation isn't ready for Release in this round. The message names why, in fixed words."""

    def __init__(self, work: str, why: str) -> None:
        super().__init__(work, f"the rotation isn't ready for Release: {why}")


def release_a_rotation(given: Given, rotation: SecretToRotate) -> Returned:
    temporary, new = _ready(given)
    secret = rotation.secret
    kept = asked(given, Step.KEEP, secret, temporary, new)
    if isinstance(kept, Returned):
        return kept
    if kept.answer.kept is None or kept.answer.old is None:
        assert kept.answer.why is not None
        line = f"the old value couldn't be kept aside before the swap: {kept.answer.why.value}"
        return Returned(Outcome.STUCK, line, stuck_on=kept.call_name)
    reply = asked(given, Step.SWITCH, secret, temporary, new, kept.answer.kept, kept.answer.old)
    if isinstance(reply, Returned):
        return reply
    answer = reply.answer
    if answer.outcome is StepOutcome.DONE:
        return Returned(
            Outcome.DONE,
            f"Change Manager takes the new value of {secret}, which opens the instance's paths,"
            " and the old one is refused; the secret holds the new value, and the temporary"
            " secret holds the old one",
        )
    assert answer.why is not None
    if answer.outcome is StepOutcome.NOT_PUT_BACK:
        line = answer.why.value
        if answer.why is not Why.A_VALUE_KEPT_NOWHERE:
            line = f"{line}, and the old value couldn't be put back"
        return Returned(Outcome.STUCK, line, stuck_on=reply.call_name)
    back = WhyReleaseFailed.THE_OLD_VALUE_IS_BACK
    return Returned(
        Outcome.FAILED,
        f"{answer.why.value}; {back.value}",
        facts=(WHY_RELEASE_FAILED.said(back),),
    )


def _ready(given: Given) -> tuple[str, Fingerprint]:
    """The temporary secret's ID and the new value's fingerprint, once this round holds SDS's
    acceptance, Verify's done line, and Make's candidate."""
    here = [entry for entry in given.entries if entry.round == given.round]
    if not any(isinstance(entry, AcceptedByCheck) for entry in here):
        raise NotReadyError(given.work, "SDS's check hasn't accepted it in this round")
    verified = any(
        isinstance(entry, StageLine)
        and entry.stage is Stage.VERIFY
        and entry.outcome is Outcome.DONE
        for entry in here
    )
    if not verified or this_round.candidate(given) is None:
        raise NotReadyError(given.work, "Verify's line isn't done, or Make made nothing")
    temporary = temporary_made(given.work, given.entries)
    new = new_value_made(given.work, given.entries)
    if temporary is None or new is None:
        raise NotReadyError(given.work, "Make's reply names no temporary secret")
    return temporary, new
