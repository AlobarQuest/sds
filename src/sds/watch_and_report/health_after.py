"""The health read after the set time, for an app Release deployed (D-154).

Once the running-commit read (`read_again`) has confirmed the app reports the merged commit, the
stage asks the health module whether the app answers its health check, at the address the
footprint's Release part keeps. The running-commit read already waited the set time, so this read
has no wait of its own, and it's never asked before that read passes. Work with no running-commit
read has no health read either.

Passed gives the done line's part that says so. Failed isn't a failed round. When
`sds.release.failing_before` gives False for the round, and the candidate holds no statement, it
asks the rollback (`revert`), then the revert's deploy and its check (`revert_deploy`), which end in
the hold, or stuck. Otherwise it raises `HealthFailedError`, holding what `failing_before` gives:
True, since an app that was already failing is alerted, never rolled back; None, since what
couldn't check calls for is open; and False for a candidate with a statement, whose hold isn't built
yet. Either way the work waits at Watch and report and is alerted past its limit (rule 21). The
reply is read only when the module itself gave it (rule 16), and strictly: one about another host or
path is couldn't check, raised by name (rule 30). The read acts on nothing and may delete nothing
(rule 25).
The module's own couldn't check is asked again up to `this_round.TRIES` tries, and after the last
try it raises `CouldntCheckError` with this read's own reason.
"""

from typing import Final

from sds.checks.result import Answer
from sds.members_and_directives.footprint import Deploys
from sds.modules.health import call as health
from sds.orchestrator.calls import Call, ModuleCall
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES
from sds.release.failing_before import failing_before_the_merge
from sds.watch_and_report.calls import Ask, CouldntCheckError, ReadReply, asked
from sds.watch_and_report.revert import reverted, rolls_back

# The call's name is what it asks.
HEALTH: Final = "the health of the member's app after the release"
WHAT: Final = "the health read after the release"
TRIES_USED: Final = (
    f"the health module couldn't check the read after the release in any of its {TRIES} tries"
)
HEALTHY: Final = "the app answers its health check"


def health_after(given: Given, part: Deploys) -> Returned | str:
    """The call to give back until the health read has its answer; then, for passed, the done
    line's part that says so. Failed gives the rollback's call when `revert.rolls_back` says so,
    and otherwise raises `HealthFailedError`."""
    answer = asked(given, _health(part), lambda data: _read(given, data, part))
    if isinstance(answer, Returned):
        return answer
    if answer is Answer.FAILED:
        before = failing_before_the_merge(given.entries, given.work, given.round)
        if rolls_back(given, before):
            return reverted(given, part)
        raise HealthFailedError(given.work, given.round, before)
    return HEALTHY


def is_the_health_read(call: Call) -> bool:
    """Whether the call is this stage's health read: its only call to the health module."""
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


class HealthFailedError(Exception):
    """The app failed its health check after the release, and no rollback is asked. `failing_before`
    is what `failing_before_the_merge` gives for the round: True, the app was already failing, so
    it's alerted only; None for couldn't check, whose handling isn't built yet; or False, for a
    candidate with a statement, whose hold isn't built yet."""

    def __init__(self, work: str, round: int, failing_before: bool | None) -> None:
        self.work = work
        self.round = round
        self.failing_before = failing_before
        super().__init__(
            f"{work}: the app failed its health check after the release in round {round}, and "
            f"{_before(failing_before)}; {_why_not_rolled_back(failing_before)}"
        )


def _why_not_rolled_back(failing_before: bool | None) -> str:
    if failing_before is None:
        return "what that calls for isn't built yet, so nothing is rolled back"
    if failing_before is True:
        return "an app already failing is alerted, never rolled back"
    return "the candidate holds a statement, whose rollback isn't built yet"


def _before(failing_before: bool | None) -> str:
    if failing_before is None:
        return "whether it was failing before the merge couldn't be checked"
    if failing_before is True:
        return "it was already failing before the merge"
    return "it wasn't failing before the merge"
