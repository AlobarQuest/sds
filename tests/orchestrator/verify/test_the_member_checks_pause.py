"""Verify's member's checks read, with each try waiting its pause: a check still running at the
first try is read again after the pause, and passes once it completes; the tries are spaced by the
pause; and after the last try, the raised error names the read's reason."""

from datetime import timedelta

from sds.checks.result import Answer
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.member_checks_call import NOT_DONE, MemberChecks
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.paused_reads import PausedReads
from sds.orchestrator.this_round import TRIES
from sds.verify import member_checks
from sds.verify.member_checks_pause import is_a_member_checks_read
from tests.orchestrator.verify.conftest import checks_answer

PAUSE = 30
RUNNING = MemberChecks(Answer.COULDNT_CHECK, reason=NOT_DONE)


def paused(verifying):
    """The GitHub module's station, pausing the member's checks read; and the time each try of that
    read reached the station."""
    flow = verifying.flow
    reached = []
    station = flow.module.script

    def keeping(placed):
        if is_a_member_checks_read(placed):
            reached.append(flow.now)
        return station(placed)

    flow.module.script = keeping
    flow.modules[MODULE] = PausedReads(
        flow.module, pause=PAUSE, clock=lambda: flow.now, pausing=is_a_member_checks_read
    )
    return reached


def to_the_first_ask(verifying):
    """Step until the member's checks read's first try is called, and not yet asked."""
    flow = verifying.to_verify()
    for _ in range(3):
        flow.step()
    return flow


def wait_out_a_pause(flow):
    """The try waits, with no reply, until its pause is over; then it has its reply."""
    assert flow.step().kind is StepKind.WAITING
    flow.now += timedelta(seconds=PAUSE - 1)
    assert flow.step().kind is StepKind.WAITING
    flow.now += timedelta(seconds=1)
    assert flow.step().kind is StepKind.REPLIED


def test_a_check_still_running_is_read_again_after_the_pause_and_passes(verifying):
    verifying.checks_by_try = {1: checks_answer(RUNNING)}
    reached = paused(verifying)
    flow = to_the_first_ask(verifying)
    wait_out_a_pause(flow)
    assert flow.step().kind is StepKind.RAN
    wait_out_a_pause(flow)
    assert verifying.outcome() is Outcome.DONE
    assert len(verifying.checks_calls()) == 2
    assert reached[1] - reached[0] >= timedelta(seconds=PAUSE)


def test_the_tries_are_spaced_by_the_pause_and_the_error_names_the_reason(verifying):
    verifying.member_checks = RUNNING
    reached = paused(verifying)
    flow = to_the_first_ask(verifying)
    wait_out_a_pause(flow)
    for _ in range(TRIES - 1):
        assert flow.step().kind is StepKind.RAN
        wait_out_a_pause(flow)
    assert len(reached) == TRIES
    gaps = [later - sooner for sooner, later in zip(reached, reached[1:], strict=False)]
    assert all(gap >= timedelta(seconds=PAUSE) for gap in gaps)
    raised = verifying.raised()
    assert raised.why == (f"{member_checks.CHECK}: {NOT_DONE}",)
