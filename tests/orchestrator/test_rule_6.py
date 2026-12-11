"""Rule 6: every stage is accounted for, and nothing needed has its own line."""

from datetime import timedelta

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, AcceptedByCheck, Outcome, StageLine
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.next_move import MoveTo, next_move
from sds.orchestrator.place import Place
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.watch_and_report.stage import NOTHING_LINE


def test_rule_6_work_that_needs_something_has_a_line_from_every_stage(flow):
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert flow.lines() == [(stage, 1, Outcome.DONE) for stage in Stage]


def test_rule_6_work_that_needs_nothing_still_has_a_line_from_every_stage(flow):
    for stage in flow.stages.values():
        if stage.stage is not Stage.DECIDE:
            stage.always(Outcome.NOTHING_NEEDED)
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert flow.lines() == [
        (stage, 1, Outcome.DONE if stage is Stage.DECIDE else Outcome.NOTHING_NEEDED)
        for stage in Stage
    ]


@pytest.mark.parametrize("stage", Stage)
def test_rule_6_work_stays_at_a_stage_that_gives_back_nothing(flow, stage):
    flow.stages[stage].script = lambda given: None
    assert flow.run_accepted().kind is StepKind.REFUSED
    assert flow.visits()[-1][0] is stage
    assert stage not in [line[0] for line in flow.lines()]


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED, Outcome.FAILED])
@pytest.mark.parametrize("line", ["", "  "])
def test_rule_6_an_outcome_without_its_line_is_refused(flow, outcome, line):
    flow.stages[Stage.INTAKE].script = lambda given: Returned(outcome, line)
    assert flow.run().kind is StepKind.REFUSED
    assert flow.lines() == []


def test_rule_6_a_round_that_failed_at_make_has_a_line_at_verify(flow):
    flow.stages[Stage.MAKE].always(Outcome.FAILED)
    flow.run()
    assert flow.lines()[3:] == [
        (stage, round, outcome)
        for round in (1, 2, 3)
        for stage, outcome in (
            (Stage.MAKE, Outcome.FAILED),
            (Stage.VERIFY, Outcome.NOTHING_NEEDED),
        )
    ]


def test_rule_6_the_line_for_a_round_that_failed_at_make_says_why(flow):
    flow.stages[Stage.MAKE].always(Outcome.FAILED)
    flow.run()
    at_verify = [line for line in flow.of(StageLine) if line.stage is Stage.VERIFY]
    assert all("Make failed" in line.line for line in at_verify)


AFTER_DECIDE = (Stage.MAKE, Stage.VERIFY, Stage.RELEASE)


def decide_needs_nothing(flow, door):
    flow.stages[Stage.INTAKE].script = lambda given: Returned(
        Outcome.DONE, "Intake was done", facts=(DOOR.said(door),)
    )
    flow.stages[Stage.DECIDE].always(Outcome.NOTHING_NEEDED)
    flow.join_watch_and_report()


def test_rule_6_decide_needing_nothing_moves_to_the_last_stage_with_the_others_accounted_for(
    flow,
):
    here = Place(
        work=flow.work,
        stage=Stage.DECIDE,
        round=1,
        arrived_at=flow.start,
        door=Door.SOMEONE_ASKED,
    )
    then = next_move(here, Outcome.NOTHING_NEEDED, flow.budget)
    assert then == MoveTo(Stage.WATCH_AND_REPORT, 1, accounts_for=AFTER_DECIDE)


@pytest.mark.parametrize("door", Door)
def test_rule_6_after_decide_needs_nothing_no_later_stage_or_station_is_called(flow, door):
    decide_needs_nothing(flow, door)
    assert flow.run().kind is StepKind.FINISHED
    assert all(flow.stages[stage].given == [] for stage in AFTER_DECIDE)
    assert (flow.person.placed, flow.model.placed, flow.module.placed) == ([], [], [])


@pytest.mark.parametrize("door", Door)
def test_rule_6_after_decide_needs_nothing_each_later_stage_has_its_line(flow, door):
    decide_needs_nothing(flow, door)
    flow.run()
    assert flow.lines() == [
        (Stage.INTAKE, 1, Outcome.DONE),
        (Stage.PROPOSE, 1, Outcome.DONE),
        *[(stage, 1, Outcome.NOTHING_NEEDED) for stage in (Stage.DECIDE, *AFTER_DECIDE)],
        (Stage.WATCH_AND_REPORT, 1, Outcome.NOTHING_NEEDED),
    ]
    later = [line for line in flow.of(StageLine) if line.stage in AFTER_DECIDE]
    assert all("Decide" in line.line and "failed" not in line.line for line in later)
    assert flow.of(StageLine)[-1].line == NOTHING_LINE


@pytest.mark.parametrize("door", Door)
def test_rule_6_after_decide_needs_nothing_nothing_reaches_release_as_a_candidate(flow, door):
    decide_needs_nothing(flow, door)
    flow.run()
    assert flow.visits()[-2:] == [(Stage.DECIDE, 1), (Stage.WATCH_AND_REPORT, 1)]
    assert flow.of(AcceptedByCheck) == []
    assert flow.of(Accepted) == []


def test_rule_6_work_decide_needed_nothing_for_is_finished_and_never_past_its_limit(flow):
    decide_needs_nothing(flow, Door.SOMETHING_HAPPENED)
    flow.run()
    assert flow.step().kind is StepKind.FINISHED
    assert flow.orchestrator.past_limit(flow.work, flow.now + timedelta(days=30)) is None


@pytest.mark.parametrize("kept_lines", range(len(AFTER_DECIDE) + 1))
def test_rule_6_a_retry_after_some_later_lines_were_added_adds_each_once(flow, kept_lines):
    """A step that stopped partway through the lines, or before the move, is safe to run again."""
    decide_needs_nothing(flow, Door.SOMEONE_ASKED)
    flow.run()
    whole = list(flow.record.kept)
    del flow.record.kept[len(whole) - 2 - len(AFTER_DECIDE) + kept_lines :]
    flow.now = flow.now.replace(hour=1)
    assert flow.run().kind is StepKind.FINISHED
    assert flow.record.kept == whole
