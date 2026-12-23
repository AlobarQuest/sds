"""While a member's app goes back to the commit before a merge and its default branch still holds
the merge, no other work of that member is released (D-154). The wait ends once the branch holds the
revert, or with the Warden's close. Work stuck before the app is back, another member's work, and a
backup make nothing wait."""

from dataclasses import replace

import pytest

from sds.members_and_directives.kinds_of_change import BACKUP
from sds.orchestrator.conveyor import NO_WORKS, StepKind
from sds.orchestrator.entries import Called, Closed
from sds.orchestrator.stages import Stage
from sds.watch_and_report.app_back import RUNNING
from tests.orchestrator.beside_a_rollback.conftest import OTHER_WORK
from tests.watch_and_report.conftest import CHECKS_FAILED, COMMIT, OTHER


def waits(beside, work=OTHER_WORK):
    """Whether the other work's step waits for the rollback, naming the work rolled back."""
    kept = len(beside.flow.record.kept)
    step = beside.step_of(work)
    if step.kind is not StepKind.WAITING:
        return False
    assert "is rolled back" in step.reason
    assert beside.flow.work in step.reason
    assert step.alert is False
    assert len(beside.flow.record.kept) == kept
    return True


def test_other_work_waits_from_the_rollbacks_first_ask(beside):
    flow = beside.flow
    beside.other()
    for _ in range(200):
        if any(call.name == RUNNING for call in flow.of(Called)):
            break
        if flow.step().kind is StepKind.WAITING:
            flow.accept()
        beside.watching._made_here()
    else:
        pytest.fail("the rollback was never asked")
    assert waits(beside)


def test_other_work_waits_until_the_default_branch_holds_the_revert(beside):
    beside.other()
    assert beside.watching.run().kind is StepKind.CHANGE_HELD
    assert waits(beside)
    assert beside.watching.run().kind is StepKind.CHANGE_HELD
    assert not waits(beside)


def test_it_waits_while_the_work_is_stuck_with_the_branch_behind_until_the_close(beside):
    beside.watching.checks = [CHECKS_FAILED]
    beside.other()
    assert beside.watching.rolls_back().kind is StepKind.STUCK
    assert waits(beside)
    flow = beside.flow
    flow.record.add(
        Closed(work=flow.work, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.warden, at=flow.now)
    )
    assert not waits(beside)


def test_it_doesnt_wait_for_work_stuck_before_its_app_was_back(beside):
    beside.watching.reads = [COMMIT, OTHER]
    beside.other()
    assert beside.watching.run().kind is StepKind.STUCK
    assert not waits(beside)


def test_a_call_already_out_waits_too_and_isnt_asked(beside):
    beside.asks(beside.other())
    beside.watching.run()
    asked = len(beside.flow.module.placed)
    assert waits(beside)
    assert len(beside.flow.module.placed) == asked


def test_another_members_work_and_a_backup_dont_wait(beside):
    beside.other("another-members", member="member-2")
    beside.other("backup-1", kind=BACKUP.name)
    beside.watching.run()
    assert not waits(beside, "another-members")
    assert not waits(beside, "backup-1")


def test_with_no_list_of_works_the_step_is_refused_and_adds_nothing(beside):
    beside.other()
    beside.watching.run()
    kept = len(beside.flow.record.kept)
    orchestrator = replace(beside.flow.orchestrator, works=None)
    step = orchestrator.step(OTHER_WORK, beside.flow.now)
    assert (step.kind, step.reason) == (StepKind.REFUSED, NO_WORKS)
    assert len(beside.flow.record.kept) == kept
