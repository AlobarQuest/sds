"""Rule 9: a change that breaks the app never successfully rolled out. A health read that fails
after the release never gives Watch and report's done line, whatever the app's health was before
the merge, whatever the rollback answers, and whether or not the revert went live, and neither does
one that couldn't be checked. Held work never gives a done line on the conveyor, on any later
step."""

import pytest

from sds.modules.github.revert_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from sds.watch_and_report.revert import REVERT, RevertRefusedError
from sds.watch_and_report.revert_deploy import (
    REVERT_DEPLOY,
    REVERT_READ,
    RevertDeployRefusedError,
    RevertHeadMovedError,
)
from tests.orchestrator.watch_and_report.conftest import Watching
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    COMMIT,
    COULDNT,
    DEPLOY_REFUSED,
    DEPLOYS,
    FAILED,
    HEAD_MOVED,
    NOT_REVERTED,
    PASSED,
    REVERT_COMMIT,
    WRITTEN,
    AtWatch,
    called,
    deploy_due,
    deploy_reply,
    health_due,
    health_reply,
    held,
    read_reply,
    refused,
    revert_due,
    revert_read_due,
    revert_reply,
    station,
)


@pytest.mark.parametrize("before", [FAILED, COULDNT, None])
def test_rule_9_a_failed_health_read_never_gives_a_done_line(before):
    health_due(before).reply(HEALTH, health_reply(FAILED)).raised(HealthFailedError)


def test_rule_9_a_refused_rollback_never_gives_a_done_line():
    at = revert_due()
    assert called(at.run()).name == REVERT

    at.reply(REVERT, revert_reply(refused(Why.BRANCH_MOVED))).raised(RevertRefusedError)


@pytest.mark.parametrize(
    ("station_answers", "kind"),
    [
        ({"heads": [HEAD_MOVED]}, RevertHeadMovedError),
        ({"deploys": [DEPLOY_REFUSED]}, RevertDeployRefusedError),
    ],
    ids=["head moved", "deploy refused"],
)
def test_rule_9_a_written_revert_not_live_never_gives_a_done_line(station_answers, kind):
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)
    answers = {"healths": [FAILED], "reads": [COMMIT], **station_answers}

    with pytest.raises(kind):
        at.answer(station(**answers))

    at.raised(kind)


@pytest.mark.parametrize(
    "station_answers",
    [
        {"reads": [COMMIT, REVERT_COMMIT]},
        {"reverts": [ALREADY_REVERTED], "reads": [COMMIT, REVERT_COMMIT]},
    ],
    ids=["revert live", "already there, revert live"],
)
def test_rule_9_a_written_revert_live_gives_the_hold_and_no_done_line(station_answers):
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)
    answers = {"healths": [FAILED], "reads": [COMMIT], **station_answers}

    _, returned = at.answer(station(**answers))

    held(returned)


def test_rule_9_the_revert_live_still_gives_no_done_line_on_a_second_run():
    at = revert_read_due().reply(REVERT_READ, read_reply(REVERT_COMMIT))

    held(at.run())
    held(at.run())


def test_rule_9_held_work_never_gives_a_done_line_on_any_later_step():
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT, REVERT_COMMIT], [PASSED, FAILED]
    flow = watching.run_to_watch_and_report()

    kinds = [flow.step().kind for _ in range(24)]

    assert kinds[-1] is StepKind.CHANGE_HELD
    assert StepKind.FINISHED not in kinds
    assert watching.lines() == []


def test_rule_9_a_refused_revert_deploy_never_gives_a_done_line():
    deploy_due(WRITTEN).reply(REVERT_DEPLOY, deploy_reply(DEPLOY_REFUSED)).raised(
        RevertDeployRefusedError
    )


def test_rule_9_a_rollback_that_couldnt_be_checked_never_gives_a_done_line():
    at = revert_due()
    for number in range(1, TRIES + 1):
        assert at.run().outcome is Outcome.CALL
        at.reply(try_name(REVERT, number), revert_reply(NOT_REVERTED))

    at.raised(CouldntCheckError)


def test_rule_9_a_health_read_that_couldnt_be_checked_never_gives_a_done_line():
    at = health_due()
    for number in range(1, TRIES + 1):
        at.reply(try_name(HEALTH, number), health_reply(COULDNT))

    at.raised(CouldntCheckError)
