"""At Release, before its first ask there, a restart waits while the member's other unfinished work
is at Release, and other work waits while a restart of the member has asked there. Work at Make or
Verify, another member's work, a backup, and ended work hold nothing back."""

import pytest

from sds.orchestrator.conveyor import NO_WORKS, StepKind
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from tests.orchestrator.beside_a_restart.conftest import (
    APP_DOWN,
    DEPLOY,
    DEPLOY_WORK,
    DUMP,
    RESTART_WORK,
)


def test_a_restart_waits_at_release_while_the_members_other_work_is_there(flow):
    flow.at(DEPLOY_WORK, DEPLOY, Stage.RELEASE)
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)

    step = flow.step_of(RESTART_WORK)

    assert (step.kind, step.alert) == (StepKind.WAITING, False)
    assert DEPLOY_WORK in step.reason
    assert not flow.released(RESTART_WORK)


def test_the_restart_goes_on_once_the_other_work_leaves_release(flow):
    flow.at(DEPLOY_WORK, DEPLOY, Stage.RELEASE)
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)
    flow.step_of(RESTART_WORK)
    flow.record.add(
        Moved(
            work=DEPLOY_WORK, stage=Stage.WATCH_AND_REPORT, round=1, by=flow.instance, at=flow.now
        )
    )

    assert flow.step_of(RESTART_WORK).kind is StepKind.RAN
    assert flow.released(RESTART_WORK)


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY, Stage.WATCH_AND_REPORT])
def test_the_members_work_away_from_release_holds_no_restart_back(flow, stage):
    flow.at(DEPLOY_WORK, DEPLOY, stage)
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)

    assert flow.step_of(RESTART_WORK).kind is StepKind.RAN


def test_another_members_work_and_a_backup_at_release_hold_no_restart_back(flow):
    flow.at(DEPLOY_WORK, DEPLOY, Stage.RELEASE, member="member-2")
    flow.at("backup-1", DUMP, Stage.RELEASE)
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)

    assert flow.step_of(RESTART_WORK).kind is StepKind.RAN


def test_a_deploy_waits_at_release_while_a_restart_that_asked_is_there(flow):
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)
    flow.asks(RESTART_WORK)
    flow.at(DEPLOY_WORK, DEPLOY, Stage.RELEASE)

    step = flow.step_of(DEPLOY_WORK)

    assert step.kind is StepKind.WAITING
    assert RESTART_WORK in step.reason
    assert not flow.released(DEPLOY_WORK)


def test_beside_a_restart_that_hasnt_asked_the_deploy_goes_on_and_the_restart_waits(flow):
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)
    flow.at(DEPLOY_WORK, DEPLOY, Stage.RELEASE)

    assert flow.step_of(DEPLOY_WORK).kind is StepKind.RAN
    assert flow.step_of(RESTART_WORK).kind is StepKind.WAITING


def test_work_that_has_asked_at_release_goes_on_beside_anything(flow):
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)
    flow.asks(RESTART_WORK)
    flow.at(DEPLOY_WORK, DEPLOY, Stage.RELEASE)
    flow.asks(DEPLOY_WORK)

    assert flow.step_of(DEPLOY_WORK).kind is not StepKind.WAITING
    assert flow.step_of(RESTART_WORK).kind is not StepKind.WAITING


def test_with_no_list_of_works_joined_the_members_work_at_release_is_refused(flow):
    flow.works = None
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)

    assert flow.step_of(RESTART_WORK) == flow.step_of(RESTART_WORK)
    step = flow.step_of(RESTART_WORK)
    assert (step.kind, step.reason) == (StepKind.REFUSED, NO_WORKS)
    assert not flow.released(RESTART_WORK)


def test_two_restarts_of_the_member_dont_wait_on_each_other(flow):
    flow.at(RESTART_WORK, APP_DOWN, Stage.RELEASE)
    flow.at("restart-2", APP_DOWN, Stage.RELEASE)

    assert flow.step_of(RESTART_WORK).kind is StepKind.RAN
    flow.asks(RESTART_WORK)
    assert flow.step_of("restart-2").kind is StepKind.WAITING
