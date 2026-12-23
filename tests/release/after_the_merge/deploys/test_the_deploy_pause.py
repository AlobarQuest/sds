"""Release's deploy ask, with each try after the first waiting its pause (rule 21): the first try
is asked at once, each later try waits the pause from when it was first asked, after the Warden's
retry too, and no other call waits for it."""

from datetime import timedelta

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.orchestrator.calls import Asked, ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.paused_reads import PausedReads
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.release.deploy import DEPLOY, HEAD, READ
from sds.release.deploy_pause import is_a_later_deploy_try
from sds.watch_and_report.app_back import ROLLBACK_DEPLOY
from tests.release.after_the_merge.deploys.conftest import (
    COULDNT_DEPLOY,
    Deploying,
    retried,
    tried,
)

PAUSE = 30


def paused(deploying):
    """The secret store module's station, pausing the deploy's later tries; and the time each try
    of the deploy reached the station."""
    flow = deploying.flow
    reached = []
    answer = deploying.landlord.answer

    def keeping(placed):
        reached.append(flow.now)
        return answer(placed)

    deploying.landlord.answer = keeping
    flow.modules[SECRET_STORE] = PausedReads(
        deploying.landlord, pause=PAUSE, clock=lambda: flow.now, pausing=is_a_later_deploy_try
    )
    return reached


def test_the_deploys_later_tries_each_wait_the_pause_and_the_first_doesnt():
    deploying = Deploying()
    deploying.answers = {tried(DEPLOY, number): COULDNT_DEPLOY for number in range(1, TRIES)}
    reached = paused(deploying)
    flow = deploying.steps_to(DEPLOY)
    assert flow.step().kind is StepKind.REPLIED
    for number in range(2, TRIES + 1):
        assert flow.step().kind is StepKind.RAN
        assert deploying.names()[-1] == tried(DEPLOY, number)
        assert flow.step().kind is StepKind.WAITING
        flow.now += timedelta(seconds=PAUSE - 1)
        assert flow.step().kind is StepKind.WAITING
        flow.now += timedelta(seconds=1)
        assert flow.step().kind is StepKind.REPLIED
    assert len(reached) == TRIES
    gaps = [later - sooner for sooner, later in zip(reached, reached[1:], strict=False)]
    assert all(gap >= timedelta(seconds=PAUSE) for gap in gaps)
    assert flow.step().kind is StepKind.RAN
    assert deploying.names()[-1] == READ


def asked(name, stage=Stage.RELEASE):
    call = ModuleCall(name=name, ask="made-up", module=SECRET_STORE)
    return Asked(work="work-1", stage=stage, round=1, call=call)


@pytest.mark.parametrize(
    ("name", "stage", "waits"),
    [
        (DEPLOY, Stage.RELEASE, False),
        (tried(DEPLOY, 2), Stage.RELEASE, True),
        (tried(DEPLOY, TRIES), Stage.RELEASE, True),
        (retried(DEPLOY, 1), Stage.RELEASE, False),
        (tried(retried(DEPLOY, 1), 2), Stage.RELEASE, True),
        (tried(HEAD, 2), Stage.RELEASE, False),
        (tried(DEPLOY, 2), Stage.WATCH_AND_REPORT, False),
        (ROLLBACK_DEPLOY, Stage.WATCH_AND_REPORT, False),
        (tried(ROLLBACK_DEPLOY, 2), Stage.WATCH_AND_REPORT, True),
        (tried(retried(ROLLBACK_DEPLOY, 1), 2), Stage.WATCH_AND_REPORT, True),
        (tried(ROLLBACK_DEPLOY, 2), Stage.RELEASE, False),
    ],
)
def test_only_a_later_try_of_releases_or_the_rollbacks_deploy_waits(name, stage, waits):
    assert is_a_later_deploy_try(asked(name, stage)) is waits
