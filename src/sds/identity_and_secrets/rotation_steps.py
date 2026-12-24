"""How a stage asks one of a rotation's steps and reads its reply, the same at every stage.

A stage's rotation code (`sds.make.rotation`, `sds.verify.rotation`, `sds.release.rotation`, and
`sds.watch_and_report.rotation`) asks the secret store module one step at a time. Until this round
holds a reply, the stage gives back the step's call: it may act on the secret the work names, or,
for each delete, on the temporary secret it deletes and names first (rule 25); the confirm acts on
nothing. The reply is read only when the module itself gave it, never a person standing in (rule
16), and strictly (rule 30). When the module couldn't check, the stage asks again, each try under
its own name, up to `TRIES` tries in the round (rule 21); after the Warden's retry, under new names.
After the last try's couldn't check, or a reply a person gave, the stage raises by name, so the work
stays where it is and its time limit raises it: couldn't check is never read as done.

The temporary secret's ID is the one Make's reply gave: the record keeps it there, and in no
setting (the Warden, 2026-12-03).
"""

from dataclasses import dataclass

from sds.identity_and_secrets.landlord_replies import MODULE
from sds.identity_and_secrets.rotation_call import Outcome, Step, StepAnswer, ask, read_reply
from sds.identity_and_secrets.rotation_call import asked as asked_step
from sds.identity_and_secrets.rotation_words import words_of
from sds.identity_and_secrets.values import Fingerprint
from sds.orchestrator.calls import Call, ModuleCall
from sds.orchestrator.entries import Outcome as StageOutcome
from sds.orchestrator.entries import SecretToRotate
from sds.orchestrator.place import rotation_of
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES, after_retries, by_the_module, tries


class RotationStepError(WorkSaysWhyError):
    """A step's reply that can't be used: a person's, or the module's couldn't check after every
    try. The message names the work, the step, and why, in fixed words, never the reply."""

    def __init__(self, work: str, step: str, why: str) -> None:
        super().__init__(work, f"the rotation's step to {step} {why}")


@dataclass(frozen=True)
class StepReply:
    """A step's answer, and the call name of the reply that gave it."""

    answer: StepAnswer
    call_name: str


def the_rotation(given: Given) -> SecretToRotate | None:
    """The work's first entry, when the work is a rotation."""
    return rotation_of(given.work, given.entries)


def asked(
    given: Given,
    step: Step,
    secret: str,
    temporary: str | None = None,
    new: Fingerprint | None = None,
    kept: str | None = None,
    old: Fingerprint | None = None,
) -> Returned | StepReply:
    """The step's call, while it's to be asked, or its answer once the module gave one. The keep
    and the switch name the new value's fingerprint too, and the switch the old value's copy and
    its fingerprint."""
    words = words_of(secret)
    name = after_retries(given, step.value)
    tried = tries(given, name)
    if tried.replied is None:
        assert tried.next_name is not None
        return _call(tried.next_name, step, secret, temporary, new, (kept, old))
    if not by_the_module(tried.replied):
        said = "was answered by a person, not the module"
        raise RotationStepError(given.work, words.step(step), said)
    answer = read_reply(step, secret, temporary, tried.replied.reply.data)
    again = tried.asked_again(answer.outcome is Outcome.COULDNT_CHECK)
    if again is not None:
        return _call(again, step, secret, temporary, new, (kept, old))
    if answer.outcome is Outcome.COULDNT_CHECK:
        assert answer.why is not None
        said = f"couldn't check in any of its {TRIES} tries: {words.why(answer.why)}"
        raise RotationStepError(given.work, words.step(step), said)
    return StepReply(answer, tried.replied.name)


def is_a_confirm(call: Call) -> bool:
    """Whether the call is a rotation's health read after the switch, which waits the set time
    from the work's arrival at Watch and report, as the running-commit read does (D-149)."""
    if not isinstance(call, ModuleCall) or call.module != MODULE:
        return False
    try:
        step, _, _ = asked_step(call.ask)
    except ValueError:
        # Not swallowed: an ask of another shape isn't a rotation's step, so it isn't the confirm.
        return False
    return step is Step.CONFIRM


def _call(
    name: str,
    step: Step,
    secret: str,
    temporary: str | None,
    new: Fingerprint | None,
    copy: tuple[str | None, Fingerprint | None],
) -> Returned:
    if step in (Step.DELETE, Step.DELETE_KEPT):
        assert temporary is not None
        acts_on, deletes = (temporary,), (temporary,)
    else:
        acts_on, deletes = ((), ()) if step is Step.CONFIRM else ((secret,), ())
    call = ModuleCall(
        name=name,
        ask=ask(step, secret, temporary, new, *copy),
        module=MODULE,
        may_act_on=acts_on,
        may_delete=deletes,
    )
    said = f"the secret store module is asked to {words_of(secret).step(step)}"
    return Returned(StageOutcome.CALL, said, call=call)
