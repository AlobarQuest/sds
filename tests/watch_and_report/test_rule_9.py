"""Rule 9: a change that breaks the app never successfully rolled out. A health read that fails
after the release never gives Watch and report's done line, whatever the app's health was before
the merge, whatever the rollback answers, and whether or not the revert went live, and neither does
one that couldn't be checked."""

import pytest

from sds.modules.github.revert_answers import Why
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
    RevertLiveError,
)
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
        ({"reads": [COMMIT, REVERT_COMMIT]}, RevertLiveError),
        ({"reverts": [ALREADY_REVERTED], "reads": [COMMIT, REVERT_COMMIT]}, RevertLiveError),
    ],
    ids=["head moved", "deploy refused", "revert live", "already there, revert live"],
)
def test_rule_9_a_written_revert_live_or_not_never_gives_a_done_line(station_answers, kind):
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)
    answers = {"healths": [FAILED], "reads": [COMMIT], **station_answers}

    with pytest.raises(kind):
        at.answer(station(**answers))

    at.raised(kind)


def test_rule_9_the_revert_live_still_gives_no_done_line_on_a_second_run():
    at = revert_read_due().reply(REVERT_READ, read_reply(REVERT_COMMIT))

    at.raised(RevertLiveError)
    at.raised(RevertLiveError)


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
