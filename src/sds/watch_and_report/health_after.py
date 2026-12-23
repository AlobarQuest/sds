"""The health read after the set time, for an app Release deployed (D-154), and the one home of
what a failed one calls for (D-157 A).

Once the running-commit read (`read_again`) has confirmed the app reports the merged commit, the
stage asks the health module whether the app answers its health check, at the address the
footprint's Release part keeps. The running-commit read already waited the set time, so this read
has no wait of its own, and it's never asked before that read passes. Work with no running-commit
read has no health read either.

Passed gives the done line's part that says so. Failed isn't a failed round. `FailedHealth` holds
what it calls for, from what `sds.release.failing_before` gives for the round, whether the candidate
holds a statement, and whether the Warden has retried the health read here. When the app wasn't
failing before the merge, and the candidate holds no statement, it asks the rollback: the app back
first, which ends in the hold (`app_back`), then the default branch after it (`revert`), or stuck.
When SDS can't say whether the app was failing before (None), and the candidate holds no statement,
the work waits at Watch and report for the Warden's retry (D-157 A), which names this read's reply;
after it, the stage asks the rollback the same way, and never asks the health address again, so the
failed check stands (D-110). When the candidate holds a statement, and the app wasn't failing before
the merge, or SDS can't say, Release changed more than files, which a revert doesn't undo: the stage
gives back held at once, with a hold that names this read's failed try and no commit, and asks no
rollback (D-154 addition 3). The conveyor records the `Held` entry, and there's nothing to retry, so
the work waits until it's closed or cancelled and the Warden lifts the hold (D-156 change 4).
Otherwise it raises `HealthFailedError`: for True, since an app that was already failing is alerted,
never rolled back or held (D-154 addition 1); and for None before the Warden's retry. Either way the
work waits at Watch and report and is alerted past its limit (rule 21).

The reply is read only when the module itself gave it (rule 16), and strictly: one about another
host or path is couldn't check, raised by name (rule 30). The Warden's acts read it from the record
alone, against the address its own call asked (`health_failed`). The read acts on nothing and may
delete nothing (rule 25). The module's own couldn't check is asked again up to `this_round.TRIES`
tries, and after the last try it raises `CouldntCheckError` with this read's own reason.
"""

from dataclasses import dataclass
from typing import Final

from sds.checks.result import Answer
from sds.members_and_directives.footprint import Deploys
from sds.modules.health import call as health
from sds.orchestrator.calls import Call, ModuleCall
from sds.orchestrator.entries import Called, Outcome
from sds.orchestrator.place import retried_here
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Hold, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, by_the_module, tries, try_name
from sds.release.failing_before import failing_before_the_merge
from sds.watch_and_report.calls import Ask, CouldntCheckError, ReadReply, answered
from sds.watch_and_report.read_again import merged_candidate
from sds.watch_and_report.revert import reverted

# The call's name is what it asks.
HEALTH: Final = "the health of the member's app after the release"
WHAT: Final = "the health read after the release"
TRIES_USED: Final = (
    f"the health module couldn't check the read after the release in any of its {TRIES} tries"
)
HEALTHY: Final = "the app answers its health check"
HELD_LINE: Final = (
    "the app failed its health check after the release, and the release changed a setting, which a "
    "revert doesn't undo, so nothing is rolled back and the change is held"
)


@dataclass(frozen=True)
class FailedHealth:
    """What this round's failed health read after the release calls for. `failing_before` is what
    `failing_before_the_merge` gives for the round: None for couldn't check. `statement` is whether
    the candidate holds one, and `retried` whether the Warden has retried the health read here."""

    failing_before: bool | None
    statement: bool
    retried: bool

    @property
    def rolls_back(self) -> bool:
        """Whether the stage asks the rollback: the candidate holds no statement, and the app
        wasn't failing before the merge, or SDS can't say and the Warden has retried (D-157 A)."""
        if self.statement:
            return False
        return self.failing_before is False or (self.failing_before is None and self.retried)

    @property
    def waits_for_the_retry(self) -> bool:
        """Whether the work waits for the Warden's retry, which asks the rollback: SDS can't say
        whether the app was failing before the merge, the candidate holds no statement, and the
        Warden hasn't retried yet (D-157 A)."""
        return self.failing_before is None and not self.statement and not self.retried

    @property
    def holds_as_it_is(self) -> bool:
        """Whether the work is held with nothing rolled back: the candidate holds a statement, so
        Release changed more than files, which a revert doesn't undo, and the app wasn't failing
        before the merge, or SDS can't say (D-154 addition 3, D-157)."""
        return self.statement and self.failing_before is not True


def health_after(given: Given, part: Deploys) -> Returned | str:
    """The call to give back until the health read has its answer; then, for passed, the done
    line's part that says so. Failed gives the rollback's call when `FailedHealth.rolls_back` says
    so, the hold with no commit, on the failed try, when `FailedHealth.holds_as_it_is` says so, and
    otherwise raises `HealthFailedError`."""
    found = answered(given, _health(part), lambda data: _read(given, data, part))
    if isinstance(found, Returned):
        return found
    if found.answer is Answer.FAILED:
        failed = _failed(given)
        if failed.rolls_back:
            return reverted(given, part)
        if failed.holds_as_it_is:
            return Returned(Outcome.HELD, HELD_LINE, held=Hold(found.name, None))
        raise HealthFailedError(given.work, given.round, failed)
    return HEALTHY


def health_failed(given: Given) -> FailedHealth | None:
    """What this round's health read after the release calls for, when it failed, read from the
    record alone, for the Warden's acts. None when its latest try has no reply, the module itself
    didn't give it (rule 16), its answer isn't failed, or its ask or its reply can't be read
    strictly against the address its own call asked (rule 30)."""
    replied = tries(given, HEALTH).replied
    if replied is None or not by_the_module(replied):
        return None
    call = next(
        (
            entry.call
            for entry in given.entries
            if isinstance(entry, Called)
            and (entry.stage, entry.round, entry.name) == (given.stage, given.round, replied.name)
        ),
        None,
    )
    if not (isinstance(call, ModuleCall) and is_the_health_read(call)):
        return None
    try:
        host, path = health.asked(call.ask)
    except ValueError:
        # Not swallowed: an ask the record can't read isn't a failed read, so there's no case.
        return None
    if health.read_reply(replied.reply.data, host, path).answer is not Answer.FAILED:
        return None
    return _failed(given)


def names_the_health_read(name: str) -> bool:
    """Whether `name` is the name of a try of this stage's health read."""
    return name in {try_name(HEALTH, number) for number in range(1, TRIES + 1)}


def _failed(given: Given) -> FailedHealth:
    """What a failed health read in this round calls for."""
    retries = retried_here(given.entries, Stage.WATCH_AND_REPORT, given.round)
    return FailedHealth(
        failing_before=failing_before_the_merge(given.entries, given.work, given.round),
        statement=bool(merged_candidate(given).statement),
        retried=any(names_the_health_read(retry.call_name) for retry in retries),
    )


def is_the_health_read(call: Call) -> bool:
    """Whether the call is one of this stage's health reads: the one after the release, or the one
    after the app went back. Its only calls to the health module."""
    return isinstance(call, ModuleCall) and call.module == health.MODULE


def _health(part: Deploys) -> Ask:
    return Ask(
        name=HEALTH,
        what=WHAT,
        module=health.MODULE,
        ask=health.ask(part.health_host, part.health_path),
        may_act_on=(),
        may_delete=(),
        line="the health module is asked whether the member's app answers its health check",
        tries_used=TRIES_USED,
    )


def _read(given: Given, data: object, part: Deploys) -> ReadReply[Answer]:
    answer = health.read_reply(data, part.health_host, part.health_path)
    couldnt_check = answer.answer is Answer.COULDNT_CHECK
    if couldnt_check and answer.reason != health.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, WHAT)
    return ReadReply(answer.answer, couldnt_check)


class HealthFailedError(WorkSaysWhyError):
    """The app failed its health check after the release, and neither a rollback nor a hold is
    asked. `failing_before` is what `failing_before_the_merge` gives for the round: True, the app
    was already failing, so it's alerted only; or None for a candidate with no statement, so the
    work waits for the Warden's retry, which asks for the rollback and the hold (D-157 A)."""

    def __init__(self, work: str, round: int, failed: FailedHealth) -> None:
        self.work = work
        self.round = round
        self.failing_before = failed.failing_before
        super().__init__(
            work,
            f"the app failed its health check after the release in round {round}, and "
            f"{_before(failed.failing_before)}; {_why_not_rolled_back(failed)}",
        )


def _why_not_rolled_back(failed: FailedHealth) -> str:
    if failed.failing_before is True:
        return "an app already failing is alerted, never rolled back"
    return "the work waits for the Warden's retry, which asks for the rollback and the hold"


def _before(failing_before: bool | None) -> str:
    if failing_before is None:
        return "whether it was failing before the merge couldn't be checked"
    if failing_before is True:
        return "it was already failing before the merge"
    return "it wasn't failing before the merge"
