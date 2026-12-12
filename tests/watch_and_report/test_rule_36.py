"""Rule 36: a rolled-back change is held. Nothing in Watch and report's rollback, nor in the
revert's head read, deploy, or running-commit read after it, asks Release or Make again: whatever
each answers, the stage gives back only its next call, the hold, or stuck. On the conveyor, once
the app reports the revert commit, the work is held: it gets no move and no line, and later steps
ask nothing, with one revert and one deploy asked.

House rule 3 and D-154 addition 3: a candidate whose statement names a setting changed more than
files, which a revert doesn't undo. When its health read after the release fails, and the app
wasn't failing before the merge, or SDS can't say, the stage gives back the hold at once, on the
failed health read, with no revert commit and no rollback asked. An app already failing before the
merge isn't held (D-154 addition 1)."""

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.candidate import Candidate
from sds.modules.github.revert_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held, Moved, Outcome
from sds.orchestrator.stage_contract import Hold
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import try_name
from sds.propose.what_it_may_touch import ItemKind
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from sds.watch_and_report.revert import REVERT
from sds.watch_and_report.revert_deploy import REVERT_DEPLOY, REVERT_HEAD
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import (
    ALREADY_REVERTED,
    BASE,
    COULDNT,
    DEPLOY_REFUSED,
    DEPLOYS,
    FAILED,
    HEAD_MOVED,
    PASSED,
    REVERT_COMMIT,
    AtWatch,
    health_due,
    health_reply,
    held,
    refused,
    station,
)

STUCK = [
    *(({"reverts": [refused(why)]}, REVERT) for why in Why),
    ({"heads": [HEAD_MOVED]}, REVERT_HEAD),
    ({"deploys": [DEPLOY_REFUSED]}, REVERT_DEPLOY),
]
STUCK_IDS = [*(f"rollback {why.name}" for why in Why), "head moved", "deploy refused"]
LIVE = [
    {"reads": [COMMIT, REVERT_COMMIT]},
    {"reverts": [ALREADY_REVERTED], "reads": [COMMIT, REVERT_COMMIT]},
]


def _after_the_failed_health_read(answers):
    return station(**{"healths": [FAILED], "reads": [COMMIT], **answers})


@pytest.mark.parametrize(("answers", "name"), STUCK, ids=STUCK_IDS)
def test_rule_36_after_the_rollback_the_stage_gives_only_calls_then_stuck(answers, name):
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)

    _, returned = at.answer(_after_the_failed_health_read(answers))

    assert (returned.outcome, returned.stuck_on, returned.held) == (Outcome.STUCK, name, None)
    assert at.run() == returned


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
    ("answers", "stuck"),
    [
        ({"reverts": [refused(Why.BRANCH_MOVED)]}, True),
        ({"heads": [HEAD_MOVED]}, True),
        ({"deploys": [DEPLOY_REFUSED]}, True),
        ({"reads": [COMMIT], "deploys": [None]}, False),
    ],
    ids=["refused", "head moved", "deploy refused", "no deploy reply"],
)
def test_rule_36_on_the_conveyor_the_revert_adds_no_move_and_no_line(answers, stuck):
    watching = _reverting(answers)
    flow = watching.run_to_watch_and_report()
    moves = list(flow.of(Moved))

    kinds = [flow.step().kind for _ in range(16)]

    assert (StepKind.STUCK in kinds) is stuck
    assert flow.of(Held) == []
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


A_STATEMENT = ((ItemKind.SETTING, "PAGE_SIZE"),)


def _with_a_statement(before):
    at = health_due(before)
    at.made = [Candidate(commit=COMMIT, base=BASE, statement=A_STATEMENT)]
    return at


@pytest.mark.parametrize("before", [PASSED, COULDNT], ids=["not failing before", "unknown before"])
def test_rule_36_a_statement_whose_health_read_fails_is_held_with_nothing_rolled_back(before):
    returned = _with_a_statement(before).reply(HEALTH, health_reply(FAILED)).run()

    assert returned.outcome is Outcome.HELD
    assert returned.held == Hold(HEALTH, None)
    assert (returned.call, returned.names, returned.facts, returned.stuck_on) == (
        None,
        (),
        (),
        None,
    )


def test_rule_36_the_hold_names_the_try_of_the_health_read_that_failed():
    at = _with_a_statement(PASSED).reply(HEALTH, health_reply(COULDNT))
    second = try_name(HEALTH, 2)

    returned = at.reply(second, health_reply(FAILED)).run()

    assert returned.held == Hold(second, None)


def test_rule_36_a_statement_for_an_app_already_failing_before_the_merge_isnt_held():
    at = _with_a_statement(FAILED).reply(HEALTH, health_reply(FAILED))

    raised = at.raised(HealthFailedError)

    assert raised.failing_before is True
