"""Release, for a restart of a member's app that answers no health check (house rule 4; D-143,
D-145; rules 10, 21, 25).

It runs only on SDS's own check's acceptance in this round, after Verify's line (rule 10), and only
for the app the approved version may touch, which is the one the member's footprint names (rule
25); otherwise it raises by name. It gives back one call a run, each asked until its reply is in
this round, through `sds.release.asking`:

1. The restart ask, to the secret store module, whose restart caller makes it (rule 18). Its ask id
   is the work's for the Warden's retries so far (`restart_call.ask_id_of`), so SDS's own tries
   restart the app at most once (rule 21), and the Warden's retry after a couldn't check asks anew.
   Started goes on to the read. Refused gives the work out as stuck, naming the restart's reply,
   which holds the landlord's refusal, so it comes to the Warden (as D-143).
2. The health read, to the health module, at the address the footprint keeps. Passed gives the done
   line. Failed asks a new read under the next read's name, with tries of its own, so the work stays
   at Release and past Release's time limit it's an alert. Each read after the first waits the set
   time after the reply before it (`read_waits_from`), which the conveyor holds, so a restarting
   app isn't read without a pause. After `MOST_READS` reads that each failed, the work is given out
   as stuck on the last one, so the Warden decides, and the record stops growing.

Each reply is read only when the module itself gave it (rule 16), and strictly: one about another
app, ask id, host, or path is couldn't check, raised by name (rule 30). The restart's started acted
on the work's member alone, as a deploy's does; every other answer, and each read, acted on nothing.
Nothing may be deleted. The module's own couldn't check is asked again up to `this_round.TRIES`
tries, then raises `CouldntCheckError`, so the work waits at Release and is alerted past its limit
(as D-145). Every name takes the Warden's retries' suffix (`this_round.after_retries`).
"""

from datetime import datetime
from typing import Final

from sds.checks.result import Answer
from sds.identity_and_secrets import restart_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_restart import Restart
from sds.members_and_directives.footprint import Deploys
from sds.modules.health import call as health
from sds.orchestrator.calls import Call, ModuleCall
from sds.orchestrator.entries import AcceptedByCheck, Happened, Outcome, Replied, StageLine
from sds.orchestrator.place import proposed_here
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, after_retries, retry_count
from sds.propose.what_it_may_touch import ItemKind
from sds.release.asking import Ask, ReadReply, asked
from sds.release.calls import CouldntCheckError

# Each call's name is what it asks.
RESTART: Final = "the restart of the member's app"
READ: Final = "the health of the member's app after the restart"

RESTART_WHAT: Final = "the restart"
READ_WHAT: Final = "the health read after the restart"

REFUSED_LINE: Final = "the landlord refused the restart, so the work is stuck at Release"
# The reads after the restart before the work is stuck at Release.
MOST_READS: Final = 10
STILL_DOWN_LINE: Final = (
    f"the app failed its health check in each of {MOST_READS} reads after the restart, so the work"
    " is stuck at Release"
)
RESTART_TRIES_USED: Final = (
    f"the secret store module couldn't check the restart in any of its {TRIES} tries"
)
READ_TRIES_USED: Final = (
    f"the health module couldn't check the read after the restart in any of its {TRIES} tries"
)


class NotReadyError(WorkSaysWhyError):
    """The restart isn't ready for Release in this round. The message names why, in fixed words."""

    def __init__(self, work: str, why: str) -> None:
        super().__init__(work, f"the restart isn't ready for Release: {why}")


def release_a_restart(given: Given, restart: Happened) -> Returned:
    part = _ready(given)
    started = asked(
        given,
        _restart(given, part, restart.member),
        lambda data: _read_restart(given, data, part, restart.member),
    )
    if isinstance(started, Returned):
        return started
    replied, answer = started
    if answer is Restart.REFUSED:
        return Returned(Outcome.STUCK, REFUSED_LINE, stuck_on=replied.call_name)
    for number in range(1, MOST_READS + 1):
        read = asked(
            given, _health(given, part, number), lambda data: _read_health(given, data, part)
        )
        if isinstance(read, Returned):
            return read
        if read[1] is Answer.PASSED:
            return Returned(
                Outcome.DONE,
                f"the app {part.app} was restarted, and it answers its health check",
            )
    return Returned(Outcome.STUCK, STILL_DOWN_LINE, stuck_on=read[0].call_name)


def read_waits_from(given: Given, call: Call) -> datetime | None:
    """When the set time a read after the restart waits counts from: the reply to the read before
    it in this round. None for the first read, and for any other call."""
    if not _is_a_read(given, call):
        return None
    replies = [
        entry
        for entry in given.entries
        if isinstance(entry, Replied)
        and (entry.stage, entry.round) == (Stage.RELEASE, given.round)
        and entry.call_name.startswith(READ)
    ]
    return max((entry.at for entry in replies), default=None)


def is_the_restarts_read(name: str) -> bool:
    """Whether `name` is a health read's after the restart, under any retry, read, or try."""
    return name.startswith(READ)


def _is_a_read(given: Given, call: Call) -> bool:
    return (
        given.stage is Stage.RELEASE
        and isinstance(call, ModuleCall)
        and call.module == health.MODULE
        and is_the_restarts_read(call.name)
    )


def _ready(given: Given) -> Deploys:
    """The member's app, once this round holds SDS's acceptance and Verify's line, and the approved
    version may touch the app the footprint names."""
    here = [entry for entry in given.entries if entry.round == given.round]
    if not any(isinstance(entry, AcceptedByCheck) for entry in here):
        raise NotReadyError(given.work, "SDS's check hasn't accepted it in this round")
    if not any(isinstance(entry, StageLine) and entry.stage is Stage.VERIFY for entry in here):
        raise NotReadyError(given.work, "Verify has no line in this round")
    part = given.release_part
    if not isinstance(part, Deploys):
        raise NotReadyError(given.work, "the member's footprint names no app that deploys")
    approved = proposed_here(given.entries, Stage.PROPOSE, 1)
    if approved is None or not approved.version.may_touch.covers(ItemKind.APP, part.app):
        raise NotReadyError(given.work, "the approved version doesn't name the footprint's app")
    return part


def _ask_id(given: Given) -> str:
    return restart_call.ask_id_of(given.work_name(), retry_count(given))


def _restart(given: Given, part: Deploys, member: str) -> Ask:
    return Ask(
        name=after_retries(given, RESTART),
        what=RESTART_WHAT,
        module=SECRET_STORE,
        ask=restart_call.ask(part.app, _ask_id(given)),
        may_act_on=(member,),
        line="the secret store module is asked to restart the member's app",
        tries_used=RESTART_TRIES_USED,
    )


def _health(given: Given, part: Deploys, number: int) -> Ask:
    """Read `number`: the first keeps the read's name, and each later one counts."""
    name = after_retries(given, READ)
    return Ask(
        name=name if number == 1 else f"{name}, read {number}",
        what=READ_WHAT,
        module=health.MODULE,
        ask=health.ask(part.health_host, part.health_path),
        may_act_on=(),
        line="the health module is asked whether the member's app answers after the restart",
        tries_used=READ_TRIES_USED,
    )


def _read_restart(given: Given, data: object, part: Deploys, member: str) -> ReadReply[Restart]:
    answer = restart_call.read_reply(data, part.app, _ask_id(given))
    couldnt_check = answer.answer is Restart.COULDNT_CHECK
    if couldnt_check and answer.reason != restart_call.COULDNT_RESTART:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=RESTART_WHAT)
    started = answer.answer is Restart.STARTED
    return ReadReply(answer.answer, couldnt_check, (member,) if started else ())


def _read_health(given: Given, data: object, part: Deploys) -> ReadReply[Answer]:
    answer = health.read_reply(data, part.health_host, part.health_path)
    couldnt_check = answer.answer is Answer.COULDNT_CHECK
    if couldnt_check and answer.reason != health.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=READ_WHAT)
    return ReadReply(answer.answer, couldnt_check, ())
