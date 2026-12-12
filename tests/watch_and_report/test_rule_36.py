"""Rule 36: a rolled-back change is held. Nothing in Watch and report's rollback, nor in the
revert's head read, deploy, or running-commit read after it, asks Release or Make again: whatever
each answers, the stage gives back only its next call, the hold, or an error by name. On the
conveyor, once the app reports the revert commit, the work is held: it gets no move and no line,
and later steps ask nothing, with one revert and one deploy asked."""

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.modules.github.revert_answers import Why
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Held, Moved
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import RevertRefusedError
from sds.watch_and_report.revert_deploy import RevertDeployRefusedError, RevertHeadMovedError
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
    held,
    refused,
    station,
)

RAISED = [
    *(({"reverts": [refused(why)]}, RevertRefusedError) for why in Why),
    ({"heads": [HEAD_MOVED]}, RevertHeadMovedError),
    ({"deploys": [DEPLOY_REFUSED]}, RevertDeployRefusedError),
]
RAISED_IDS = [*(f"rollback {why.name}" for why in Why), "head moved", "deploy refused"]
LIVE = [
    {"reads": [COMMIT, REVERT_COMMIT]},
    {"reverts": [ALREADY_REVERTED], "reads": [COMMIT, REVERT_COMMIT]},
]


def _after_the_failed_health_read(answers):
    return station(**{"healths": [FAILED], "reads": [COMMIT], **answers})


@pytest.mark.parametrize(("answers", "kind"), RAISED, ids=RAISED_IDS)
def test_rule_36_after_the_rollback_the_stage_gives_only_calls_then_an_error(answers, kind):
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)

    with pytest.raises(kind):
        at.answer(_after_the_failed_health_read(answers))

    at.raised(kind)


@pytest.mark.parametrize("answers", LIVE, ids=["revert live", "already there, revert live"])
def test_rule_36_after_the_rollback_the_stage_gives_only_calls_then_the_hold(answers):
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)

    _, returned = at.answer(_after_the_failed_health_read(answers))

    held(returned)
    held(at.run())


def _reverting(answers):
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT], [PASSED, FAILED]
    for name, value in answers.items():
        setattr(watching, name, value)
    return watching


@pytest.mark.parametrize(
    ("answers", "kind"),
    [
        ({"reverts": [refused(Why.BRANCH_MOVED)]}, RevertRefusedError),
        ({"heads": [HEAD_MOVED]}, RevertHeadMovedError),
        ({"deploys": [DEPLOY_REFUSED]}, RevertDeployRefusedError),
        ({"reads": [COMMIT], "deploys": [None]}, None),
    ],
    ids=["refused", "head moved", "deploy refused", "no deploy reply"],
)
def test_rule_36_on_the_conveyor_the_revert_adds_no_move_and_no_line(answers, kind):
    watching = _reverting(answers)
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


def test_rule_36_once_the_revert_is_live_the_work_is_held_and_later_steps_ask_nothing():
    watching = _reverting({"reads": [COMMIT, REVERT_COMMIT]})
    flow = watching.run_to_watch_and_report()
    moves = list(flow.of(Moved))
    steps = [flow.step() for _ in range(16)]
    kinds = [step.kind for step in steps]
    first = kinds.index(StepKind.CHANGE_HELD)
    kept = list(flow.record.kept)
    stations = (watching.github, watching.running, watching.healthy, watching.landlord)
    placed = [len(each.placed) for each in stations]

    later = [flow.step() for _ in range(5)]

    assert set(kinds[first:]) == {StepKind.CHANGE_HELD}
    assert all(step == steps[first] for step in later)
    assert flow.record.kept == kept
    assert [len(each.placed) for each in stations] == placed
    [hold] = flow.of(Held)
    assert (hold.stage, hold.commit) == (Stage.WATCH_AND_REPORT, REVERT_COMMIT)
    assert flow.of(Moved) == moves
    assert watching.lines() == []
    assert len(watching.reverts_asked()) == 1
    assert len(watching.asked_of(SECRET_STORE)) == 1
