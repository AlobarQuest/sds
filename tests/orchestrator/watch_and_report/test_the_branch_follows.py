"""The default branch follows the app on the conveyor (D-154, D-158): checks still running on the
revert are read again until Watch and report's time limit, which leaves the work stuck, and the
Warden's retry starts the limit again. The client's cancel stops none of it, and its retry is
taken; Watch and report's checks read is paused as Verify's is."""

from datetime import timedelta

import pytest

from sds.checks.result import Answer
from sds.intake.answers import STORED
from sds.modules.github.member_checks_call import NOT_DONE, MemberChecks
from sds.orchestrator.calls import Asked, ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Stuck
from sds.orchestrator.stages import Stage
from sds.verify.member_checks_pause import is_a_member_checks_read
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.orchestrator.watch_and_report.stuck.conftest import wardens_retry
from tests.watch_and_report.conftest import CHECKS_FAILED, CHECKS_PASSED

STILL_RUNNING = MemberChecks(Answer.COULDNT_CHECK, reason=NOT_DONE)


@pytest.fixture
def held():
    """Work whose app is back, with nothing of its default branch asked yet."""
    watching = Watching(deployed=True).fails_and_goes_back()
    assert watching.run().kind is StepKind.CHANGE_HELD
    return watching


def asked(watching, name):
    return [entry.name for entry in watching.calls() if entry.name.startswith(name)]


def cancel(watching):
    flow = watching.flow
    flow.record.add(
        Cancelled(
            work=flow.work, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.client, at=flow.now
        )
    )


def test_checks_still_running_are_read_again_until_they_pass(held):
    held.checks = [STILL_RUNNING] * 5 + [CHECKS_PASSED]
    assert held.run().kind is StepKind.CHANGE_HELD
    assert len(asked(held, CHECKS)) == 6
    assert asked(held, PUT) == [PUT]


def test_checks_that_dont_finish_within_the_limit_leave_the_work_stuck_and_its_retry_goes_on(held):
    flow = held.flow
    held.checks = [STILL_RUNNING] * 3 + [None]
    assert held.run().kind is StepKind.WAITING
    held.checks = [STILL_RUNNING] * 100
    flow.now += flow.limits.of(Stage.WATCH_AND_REPORT) + timedelta(seconds=1)
    assert held.run().kind is StepKind.STUCK
    [stuck] = flow.of(Stuck)
    assert stuck.call_name.startswith(CHECKS)
    assert asked(held, PUT) == []

    assert wardens_retry(held) == STORED
    held.checks = [STILL_RUNNING, STILL_RUNNING, CHECKS_PASSED]
    assert held.run().kind is StepKind.CHANGE_HELD
    assert len(asked(held, PUT)) == 1
    assert len(asked(held, REVERT)) == 1


def test_the_clients_cancel_doesnt_stop_the_branch_following(held):
    cancel(held)
    assert held.run().kind is StepKind.CHANGE_HELD
    assert asked(held, PUT) == [PUT]


def test_cancelled_work_stuck_with_its_branch_behind_takes_the_wardens_retry(held):
    cancel(held)
    held.checks = [CHECKS_FAILED]
    assert held.run().kind is StepKind.STUCK
    assert wardens_retry(held) == STORED
    assert held.run().kind is StepKind.CHANGE_HELD
    assert len(asked(held, PUT)) == 1


@pytest.mark.parametrize(
    ("stage", "name", "paused"),
    [
        (Stage.WATCH_AND_REPORT, CHECKS, True),
        (Stage.WATCH_AND_REPORT, f"{CHECKS}, read 2", True),
        (Stage.WATCH_AND_REPORT, REVERT, False),
        (Stage.RELEASE, CHECKS, False),
    ],
)
def test_the_checks_read_on_the_revert_is_paused_and_no_other_call_is(stage, name, paused):
    call = ModuleCall(name=name, ask="{}", module="module-1")
    asked = Asked(work="work-1", stage=stage, round=1, call=call)
    assert is_a_member_checks_read(asked) is paused
