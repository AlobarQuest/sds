"""Release's health read before the merge, for a member's app that deploys (D-154).

Before the write is first asked at its naming in this round, Release asks the health module whether
the app answers its health check, at the address the footprint keeps. It asks once a naming: once
the write has a reply at this naming, the read isn't asked again, so a write asked again after its
own couldn't check doesn't repeat it. After the Warden's retry, the names take the retry's suffix
(`this_round.after_retries`), so the read is asked again before that write: the app may have
changed.

Passed and failed both go on to the write. A failed read isn't a failed round, and adds no line or
fact: its reply in the record is what later reads (`failing_before.failing_before_the_merge`). The
reply is read only when the module itself gave it (rule 16), and strictly: one about another host
or path is couldn't check, raised by name (rule 30). The read acts on nothing and may delete
nothing (rule 25). The module's own couldn't check is asked again up to `this_round.TRIES` tries
(rule 21), and after the last try it raises `CouldntCheckError` with this read's own reason, so the
work waits at Release and is alerted past its limit (D-145). An app that doesn't deploy, or whose
Deploy is off, has no read.

An app onboarding created answers nothing before its first deploy, which this read would hold back
for good. So for one that wasn't deployed when its onboarding was approved
(`footprint.Deploys.not_deployed_yet`), a read no try could check goes on to the write. Whether it
was failing before is then couldn't check, so a failed health read after the release waits for the
Warden (D-157 A).
"""

from typing import Final

from sds.checks.result import Answer
from sds.members_and_directives.footprint import Deploys, ReleasePart
from sds.members_and_directives.readiness import ReadyFor
from sds.modules.health import call as health
from sds.orchestrator import this_round
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES, after_retries
from sds.release.asking import Ask, ReadReply, asked
from sds.release.calls import CouldntCheckError

# The call's name is what it asks.
HEALTH: Final = "the health of the member's app before the merge"
HEALTH_WHAT: Final = "the health read before the merge"
HEALTH_TRIES_USED: Final = (
    f"the health module couldn't check the read before the merge in any of its {TRIES} tries"
)


def before_the_write(given: Given, part: ReleasePart) -> Returned | None:
    """The health read's call while it's still to be answered at this naming; None once it's
    answered, passed or failed, or when nothing is deployed, so the write goes on."""
    if not isinstance(part, Deploys) or ReadyFor.DEPLOY in part.off:
        return None
    try:
        read = asked(given, _health(given, part), lambda reply: _read_health(given, reply, part))
    except CouldntCheckError:
        # Not swallowed: raised again, unless the app isn't known to have been deployed and every
        # try is used. Each try's reply stays in the record, and is read as couldn't check.
        used = this_round.tries(given, after_retries(given, HEALTH)).next_name is None
        if part.not_deployed_yet and used:
            return None
        raise
    return read if isinstance(read, Returned) else None


def _health(given: Given, part: Deploys) -> Ask:
    return Ask(
        name=after_retries(given, HEALTH),
        what=HEALTH_WHAT,
        module=health.MODULE,
        ask=health.ask(part.health_host, part.health_path),
        may_act_on=(),
        line="the health module is asked whether the member's app answers its health check",
        tries_used=HEALTH_TRIES_USED,
    )


def _read_health(given: Given, data: object, part: Deploys) -> ReadReply[Answer]:
    answer = health.read_reply(data, part.health_host, part.health_path)
    couldnt_check = answer.answer is Answer.COULDNT_CHECK
    if couldnt_check and answer.reason != health.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=HEALTH_WHAT)
    return ReadReply(answer.answer, couldnt_check, ())
