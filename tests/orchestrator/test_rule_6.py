"""Rule 6: every stage is accounted for, and nothing needed has its own line."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, StageLine
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage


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
