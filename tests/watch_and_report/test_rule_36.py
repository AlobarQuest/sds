"""Rule 36: a rolled-back change is held. Nothing in Watch and report's rollback, nor in the
revert's head read, deploy, or running-commit read after it, asks Release or Make again: whatever
each answers, the stage gives back only its next call or an error by name, and on the conveyor the
work gets no move and no line after it."""

import pytest

from sds.modules.github.revert_answers import Why
from sds.orchestrator.conveyor import StageRaisedError
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import RevertRefusedError
from sds.watch_and_report.revert_deploy import (
    RevertDeployRefusedError,
    RevertHeadMovedError,
    RevertLiveError,
)
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    DEPLOY_REFUSED,
    DEPLOYS,
    FAILED,
    HEAD_MOVED,
    PASSED,
    REVERT_COMMIT,
    AtWatch,
    refused,
    station,
)

ENDINGS = [
    *(({"reverts": [refused(why)]}, RevertRefusedError) for why in Why),
    ({"heads": [HEAD_MOVED]}, RevertHeadMovedError),
    ({"deploys": [DEPLOY_REFUSED]}, RevertDeployRefusedError),
    ({"reads": [COMMIT, REVERT_COMMIT]}, RevertLiveError),
    ({"reverts": [ALREADY_REVERTED], "reads": [COMMIT, REVERT_COMMIT]}, RevertLiveError),
]
IDS = [
    *(f"rollback {why.name}" for why in Why),
    "head moved",
    "deploy refused",
    "revert live",
    "already there, revert live",
]


@pytest.mark.parametrize(("answers", "kind"), ENDINGS, ids=IDS)
def test_rule_36_after_the_rollback_the_stage_gives_only_calls_then_an_error(answers, kind):
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)

    with pytest.raises(kind):
        at.answer(station(**{"healths": [FAILED], "reads": [COMMIT], **answers}))

    at.raised(kind)


@pytest.mark.parametrize(
    ("answers", "kind"),
    [
        ({"reads": [COMMIT, REVERT_COMMIT]}, RevertLiveError),
        ({"reverts": [refused(Why.BRANCH_MOVED)]}, RevertRefusedError),
        ({"heads": [HEAD_MOVED]}, RevertHeadMovedError),
        ({"deploys": [DEPLOY_REFUSED]}, RevertDeployRefusedError),
        ({"reads": [COMMIT], "deploys": [None]}, None),
    ],
    ids=["revert live", "refused", "head moved", "deploy refused", "no deploy reply"],
)
def test_rule_36_on_the_conveyor_the_revert_adds_no_move_and_no_line(answers, kind):
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT], [PASSED, FAILED]
    for name, value in answers.items():
        setattr(watching, name, value)
    flow = watching.run_to_watch_and_report()
    moves = list(flow.of(Moved))

    raised = None
    for _ in range(16):
        try:
            flow.step()
        except StageRaisedError as error:
            raised = type(error.__cause__)
            break

    assert raised is kind
    assert len(watching.reverts_asked()) == 1
    assert flow.of(Moved) == moves
    assert moves[-1].stage is Stage.WATCH_AND_REPORT
    assert watching.lines() == []
