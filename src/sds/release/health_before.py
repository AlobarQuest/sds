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
work waits at Release and is alerted past its limit (D-145). An app that doesn't deploy has no read.
"""

from typing import Final

from sds.checks.result import Answer
from sds.members_and_directives.footprint import Deploys, ReleasePart
from sds.modules.health import call as health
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
    answered, passed or failed, or when the app doesn't deploy, so the write goes on."""
    if not isinstance(part, Deploys):
        return None
    read = asked(given, _health(given, part), lambda reply: _read_health(given, reply, part))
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
