"""Watch and report, for a restart of a member's app (house rule 4): the app's health, read again
after the set time.

When Release's line in this round is done and the work hasn't ended, the stage asks the health
module whether the app answers its health check, at the address the member's footprint keeps; the
conveyor holds that call until the set time from the work's arrival here has passed
(`is_the_restart_read`). Passed gives the done line, and the work ends. Failed raises
`StillDownError`, so the work waits at Watch and report and is raised to the Warden as an alert:
the restart didn't bring the app back. Work that ended, or whose restart didn't happen in this
round, has no read, and its line says nothing was needed, and why.

The reply is read only when the module itself gave it (rule 16), and strictly: one about another
host or path is couldn't check, raised by name (rule 30). The read acts on nothing and may delete
nothing (rule 25). The module's own couldn't check is asked again up to `this_round.TRIES` tries,
and after the last try it raises `CouldntCheckError`, so the work waits and is alerted (rule 21).
"""

from typing import Final

from sds.checks.result import Answer
from sds.modules.health import call as health
from sds.orchestrator.calls import Call, ModuleCall
from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import Ask, CouldntCheckError, ReadReply, answered
from sds.watch_and_report.read_again import deploys

# The call's name is what it asks.
READ: Final = "the health of the member's app after the set time from its restart"
WHAT: Final = "the health read after the restart"
TRIES_USED: Final = (
    f"the health module couldn't check the read after the restart in any of its {TRIES} tries"
)
ENDED_LINE: Final = "the work ended, so the app isn't read again"
NOT_RESTARTED_LINE: Final = "Release didn't restart the app in this round, so it isn't read again"


class StillDownError(WorkSaysWhyError):
    """The app failed its health check after the set time from its restart. The work waits at
    Watch and report, and is raised to the Warden as an alert. The app's name, from the member's
    footprint, is in the text only."""

    def __init__(self, work: str, app: str) -> None:
        super().__init__(
            work,
            "the app still fails its health check after the set time from its restart",
            f": {app}",
        )


def watch_a_restart(given: Given) -> Returned:
    if given.ended:
        return Returned(Outcome.NOTHING_NEEDED, ENDED_LINE)
    if not _restarted(given):
        return Returned(Outcome.NOTHING_NEEDED, NOT_RESTARTED_LINE)
    part = deploys(given)
    read = answered(
        given,
        Ask(
            name=READ,
            what=WHAT,
            module=health.MODULE,
            ask=health.ask(part.health_host, part.health_path),
            may_act_on=(),
            may_delete=(),
            line="the health module is asked whether the restarted app still answers",
            tries_used=TRIES_USED,
        ),
        lambda data: _read(given, data, part.health_host, part.health_path),
    )
    if isinstance(read, Returned):
        return read
    if read.answer is not Answer.PASSED:
        raise StillDownError(given.work, part.app)
    return Returned(
        Outcome.DONE, f"the app {part.app} still answers its health check after the set time"
    )


def is_the_restart_read(call: Call) -> bool:
    """Whether the call is this stage's health read after a restart, which waits the set time from
    the work's arrival at Watch and report, as the running-commit read does (D-149)."""
    return (
        isinstance(call, ModuleCall) and call.module == health.MODULE and call.name.startswith(READ)
    )


def _restarted(given: Given) -> bool:
    return any(
        isinstance(entry, StageLine)
        and (entry.stage, entry.round, entry.outcome) == (Stage.RELEASE, given.round, Outcome.DONE)
        for entry in given.entries
    )


def _read(given: Given, data: object, host: str, path: str) -> ReadReply[Answer]:
    answer = health.read_reply(data, host, path)
    couldnt_check = answer.answer is Answer.COULDNT_CHECK
    if couldnt_check and answer.reason != health.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, WHAT)
    return ReadReply(answer.answer, couldnt_check)
