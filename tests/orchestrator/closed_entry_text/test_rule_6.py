"""Rule 6 and D-151: when work that reached Make is closed or cancelled, its `Closed` or `Cancelled`
entry is the account of the stage where it stood. It says what was done there, built from the record
when the act is taken, and that stage gets no second line. A cancel says what a close at the same
stage says. Work closed or cancelled before Make keeps no text."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.budget import Budget
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Stopped
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.close.conftest import came_to_the_warden
from tests.orchestrator.closed_entry_text.conftest import (
    MADE,
    NO_LINE,
    NOTHING_MADE,
    VERIFY_HAD,
    at_verify_with_its_line,
    cancel,
    close,
    ended,
    given_its_line,
)
from tests.orchestrator.ended_after_make.conftest import lines_at
from tests.orchestrator.watch_and_report.conftest import Watching


def stopped(watching):
    step = watching.run()
    assert step.kind is StepKind.STOPPED, step
    return watching.flow


def budget_runs_out_at(stage, commits=None):
    """The stage fails with one attempt, so the work stops there."""
    watching = Watching(commits=commits)
    watching.flow.budget = Budget(attempts=1, cost=100)
    watching.flow.stages[stage].always(Outcome.FAILED)
    return stopped(watching)


def secret_in_verifys_line():
    """The record refuses Verify's line for a secret's shape, so the work stops with no line."""
    watching = Watching()
    _, value = SECRET_SAMPLES[0]
    watching.flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.DONE, f"checked {value}"
    )
    return stopped(watching)


def test_rule_6_a_cancel_at_make_names_the_candidate_make_made():
    flow = Watching().run_to(Stage.MAKE)
    assert cancel(flow) == STORED
    assert ended(flow).account == MADE


def test_rule_6_a_cancel_at_make_before_anything_was_made_says_so():
    flow = Watching(commits={}).run_to(Stage.MAKE)
    assert cancel(flow) == STORED
    assert ended(flow).account == NOTHING_MADE


def test_rule_6_a_close_at_make_says_what_a_cancel_there_says():
    flow = budget_runs_out_at(Stage.MAKE)
    assert close(flow) == STORED
    assert ended(flow).account == MADE


def test_rule_6_a_close_at_make_with_nothing_made_says_so():
    flow = budget_runs_out_at(Stage.MAKE, commits={})
    assert close(flow) == STORED
    assert ended(flow).account == NOTHING_MADE


def test_rule_6_a_cancel_at_verify_before_its_line_names_the_candidate_and_no_line():
    flow = Watching().run_to(Stage.VERIFY)
    assert cancel(flow) == STORED
    assert ended(flow).account == f"{VERIFY_HAD}; {NO_LINE}"


def test_rule_6_a_cancel_at_verify_after_its_line_says_the_line_was_given():
    flow = at_verify_with_its_line().flow
    assert cancel(flow) == STORED
    assert ended(flow).account == f"{VERIFY_HAD}; {given_its_line(Outcome.DONE)}"


def test_rule_6_a_close_at_verify_after_a_failed_line_says_so():
    flow = budget_runs_out_at(Stage.VERIFY)
    assert close(flow) == STORED
    assert ended(flow).account == f"{VERIFY_HAD}; {given_its_line(Outcome.FAILED)}"


def test_rule_6_a_close_at_verify_whose_line_was_refused_says_no_line_was_given():
    flow = secret_in_verifys_line()
    [stop] = flow.of(Stopped)
    assert stop.stage is Stage.VERIFY
    assert close(flow) == STORED
    assert ended(flow).account == f"{VERIFY_HAD}; {NO_LINE}"


@pytest.mark.parametrize("stage", [Stage.PROPOSE, Stage.DECIDE])
def test_rule_6_a_cancel_before_make_keeps_no_text(stage):
    flow = Watching().run_to(stage)
    assert cancel(flow) == STORED
    assert ended(flow).account is None


def test_rule_6_a_close_before_make_keeps_no_text():
    watching = Watching()
    came_to_the_warden(watching.flow)
    assert close(watching.flow) == STORED
    assert ended(watching.flow).account is None


@pytest.mark.parametrize("how", ["cancel", "close"])
def test_rule_6_the_stage_where_it_stood_gets_no_second_line(how):
    if how == "cancel":
        flow = Watching().run_to(Stage.MAKE)
        assert cancel(flow) == STORED
    else:
        flow = budget_runs_out_at(Stage.MAKE)
        assert close(flow) == STORED
    before = lines_at(flow, Stage.MAKE)
    assert flow.run().kind is StepKind.FINISHED
    assert lines_at(flow, Stage.MAKE) == before
    assert ended(flow).account == MADE
