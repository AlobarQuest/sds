"""Rule 36: a rolled-back change is held. The hold is in the record once the app reports the commit
before the merge, and not before, and before anything is written on GitHub. The rest of the rollback
asks neither Release nor Make again, adds no second hold, no move, and no line, and once it's done,
later steps ask nothing.

House rule 3 and D-154 addition 3: a candidate whose statement names a setting changed more than
files, which a revert doesn't undo. When its health read after the release fails, and the app
wasn't failing before the merge, or SDS can't say, the stage gives back the hold at once, on the
failed health read, with no revert commit and no rollback asked. An app already failing before the
merge isn't held (D-154 addition 1)."""

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.candidate import Candidate
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.health import call as health
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held, Moved, Outcome
from sds.orchestrator.stage_contract import Hold
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import try_name
from sds.propose.what_it_may_touch import ItemKind
from sds.watch_and_report.health_after import HEALTH, HealthFailedError
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.watch_and_report.conftest import (
    BASE,
    COULDNT,
    DEPLOY_REFUSED,
    DEPLOYS,
    FAILED,
    OTHER,
    PASSED,
    AtWatch,
    health_due,
    health_reply,
    held,
    station,
)


def test_rule_36_through_the_whole_rollback_nothing_but_the_hold_is_given_back():
    at = AtWatch(deployed=True, part=DEPLOYS, before=PASSED)

    calls, returned = at.answer(station(healths=[FAILED], reads=[COMMIT, COMMIT, BASE]))

    assert {call.module for call in calls} == {
        GITHUB,
        SECRET_STORE,
        health.MODULE,
        running_commit.MODULE,
    }
    assert at.hold is not None
    held(returned)


def _reverting(answers):
    watching = Watching(deployed=True).merges_after_a_health_read()
    watching.reads, watching.healths = [COMMIT, COMMIT, BASE], [PASSED, FAILED]
    for name, value in answers.items():
        setattr(watching, name, value)
    return watching


@pytest.mark.parametrize(
    ("answers", "stuck"),
    [
        ({"reads": [COMMIT, OTHER]}, True),
        ({"deploys": [DEPLOY_REFUSED]}, True),
        ({"deploys": [None] * 16}, False),
        ({"reads": [COMMIT, COMMIT]}, False),
    ],
    ids=["another commit", "deploy refused", "no deploy reply", "no read reply"],
)
def test_rule_36_until_the_app_is_back_the_work_isnt_held_and_no_revert_is_asked(answers, stuck):
    watching = _reverting(answers)
    flow = watching.run_to_watch_and_report()
    moves = list(flow.of(Moved))

    kinds = [flow.step().kind for _ in range(16)]

    assert (StepKind.STUCK in kinds) is stuck
    assert flow.of(Held) == []
    assert watching.reverts_asked() == []
    assert flow.of(Moved) == moves
    assert watching.lines() == []


def test_rule_36_the_work_is_held_once_and_later_steps_ask_nothing():
    watching = _reverting({})
    flow = watching.run_to_watch_and_report()
    moves = list(flow.of(Moved))
    last = watching.rolls_back()
    kept = list(flow.record.kept)
    stations = (watching.github, watching.running, watching.healthy, watching.landlord)
    placed = [len(each.placed) for each in stations]

    later = [flow.step() for _ in range(5)]

    assert last.kind is StepKind.CHANGE_HELD
    assert all(step == last for step in later)
    assert flow.record.kept == kept
    assert [len(each.placed) for each in stations] == placed
    [hold] = flow.of(Held)
    assert (hold.stage, hold.commit) == (Stage.WATCH_AND_REPORT, BASE)
    assert flow.of(Moved) == moves
    assert watching.lines() == []
    assert len(watching.reverts_asked()) == 1
    assert len(watching.asked_of(SECRET_STORE)) == 1


def test_rule_36_the_hold_is_in_the_record_before_anything_is_written_on_github():
    watching = _reverting({"reverts": [None]})
    flow = watching.flow

    assert watching.rolls_back().kind is StepKind.WAITING

    [hold] = flow.of(Held)
    [revert] = watching.reverts_asked()
    assert flow.record.kept.index(hold) < flow.record.kept.index(revert)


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
