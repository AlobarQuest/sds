"""While a member's app goes back to the commit before a merge and its default branch still holds
the merge, no other work of that member is released (D-154). The wait ends once the branch holds the
revert; `test_rule_36.py` holds that a close or a cancel doesn't end it, and that the lift does.
Work stuck or closed before the app is back, another member's work, and a backup make nothing
wait."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.intake.answers import STORED
from sds.members_and_directives.kinds_of_change import BACKUP, RESTART
from sds.orchestrator.conveyor import NO_WORKS, StepKind
from sds.orchestrator.entries import Called
from sds.orchestrator.stages import Stage
from sds.release.restart import READ as READS_THE_APP
from sds.release.restart import RESTART as ASKS_THE_RESTART
from sds.watch_and_report.app_back import ROLLBACK_DEPLOY, RUNNING
from tests.orchestrator.beside_a_rollback.conftest import OTHER_WORK
from tests.watch_and_report.conftest import COMMIT, OTHER


def asks_the_rollback(beside):
    """Step the work until its rollback's first ask, with the app not back yet."""
    flow = beside.flow
    for _ in range(200):
        if any(call.name == RUNNING for call in flow.of(Called)):
            return
        if flow.step().kind is StepKind.WAITING:
            flow.accept()
        beside.watching._made_here()
    pytest.fail("the rollback was never asked")


def test_other_work_waits_from_the_rollbacks_first_ask(beside):
    beside.other()
    asks_the_rollback(beside)
    assert beside.waits()


def test_other_work_waits_until_the_default_branch_holds_the_revert(beside):
    beside.other()
    assert beside.watching.run().kind is StepKind.CHANGE_HELD
    assert beside.waits()
    assert beside.watching.run().kind is StepKind.CHANGE_HELD
    assert not beside.waits()


def test_it_waits_while_the_work_is_stuck_with_the_branch_behind(beside):
    beside.other()
    assert beside.stuck().waits()


def test_the_close_ends_the_wait_before_the_app_is_back(beside):
    beside.other()
    asks_the_rollback(beside)
    beside.flow.now += beside.flow.limits.of(Stage.WATCH_AND_REPORT) + timedelta(seconds=1)
    assert beside.waits()
    assert beside.close() == STORED
    assert not beside.waits()


def test_the_reason_says_what_ends_the_wait(beside):
    beside.other()
    work = beside.flow.work
    says = f"the work waits at Release while {work}, of its member, is rolled back: the wait ends "
    beside.held()
    assert beside.step_of().reason == (
        f"{says}once the default branch holds the revert, or once the Warden lifts the hold on "
        f"{work}, which needs that work closed or cancelled first"
    )
    assert beside.close() == STORED
    assert beside.step_of().reason == f"{says}once the Warden lifts the hold on {work}"


def test_it_doesnt_wait_for_work_stuck_before_its_app_was_back(beside):
    beside.watching.reads = [COMMIT, OTHER]
    beside.other()
    assert beside.watching.run().kind is StepKind.STUCK
    assert not beside.waits()


def test_a_call_already_out_waits_too_and_isnt_asked(beside):
    beside.asks(beside.other())
    beside.watching.run()
    asked = len(beside.flow.module.placed)
    assert beside.waits()
    assert len(beside.flow.module.placed) == asked


def test_another_members_work_and_a_backup_dont_wait(beside):
    beside.other("another-members", member="member-2")
    beside.other("backup-1", kind=BACKUP.name)
    beside.held()
    assert not beside.waits("another-members")
    assert not beside.waits("backup-1")
    assert beside.close() == STORED
    assert not beside.waits("another-members")
    assert not beside.waits("backup-1")


def test_a_restart_doesnt_wait_for_a_rollback_whose_app_is_back(beside):
    beside.other("restart-1", kind=RESTART.name)
    beside.held()
    assert not beside.waits("restart-1")


def test_a_restart_waits_while_the_rollback_is_acting(beside):
    asks_the_rollback(beside)
    beside.other("restart-1", kind=RESTART.name)
    step = beside.step_of("restart-1")
    assert (step.kind, beside.flow.work in step.reason) == (StepKind.WAITING, True)


def test_the_rollbacks_deploy_waits_until_a_restart_thats_acting_reads_the_app(beside):
    asks_the_rollback(beside)
    beside.asks(beside.other("restart-1", kind=RESTART.name), ASKS_THE_RESTART)
    step = beside.watching.run()
    assert (step.kind, "restart-1" in step.reason) == (StepKind.WAITING, True)
    assert not any(call.name == ROLLBACK_DEPLOY for call in beside.flow.of(Called))

    beside.asks("restart-1", READS_THE_APP)
    assert beside.watching.run().kind is StepKind.CHANGE_HELD


def test_with_no_list_of_works_the_step_is_refused_and_adds_nothing(beside):
    beside.other()
    beside.watching.run()
    kept = len(beside.flow.record.kept)
    orchestrator = replace(beside.flow.orchestrator, works=None)
    step = orchestrator.step(OTHER_WORK, beside.flow.now)
    assert (step.kind, step.reason) == (StepKind.REFUSED, NO_WORKS)
    assert len(beside.flow.record.kept) == kept
