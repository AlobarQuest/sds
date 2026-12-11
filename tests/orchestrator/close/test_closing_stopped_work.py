"""D-150: the Warden may close work SDS stopped after Make, because a model's budget ran out (rule
37) or the record refused an entry for a secret's shape (rule 23). The close takes the work to
Watch and report, which deletes its round branches (D-148). Stopped work that never reached Make is
refused by name, as before.

Each work here is `Watching`'s, with Watch and report's own stage joined. The close fixture's
arrival is for the same work, at the same time.
"""

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import ModelCall, Reply
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Outcome, Stopped
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.ended_after_make.conftest import deleted, lines_at
from tests.orchestrator.watch_and_report.conftest import Watching

CLOSED = "nothing was needed, because the Warden closed the work"


def budget_at_make():
    """Make fails, with one attempt: the stop accounts for Verify, and the work stops at Make."""
    watching = Watching()
    watching.flow.budget = Budget(attempts=1, cost=100)
    watching.flow.stages[Stage.MAKE].always(Outcome.FAILED)
    return watching


def budget_at_verify():
    """Verify fails, with one attempt: the work stops at Verify."""
    watching = Watching()
    watching.flow.budget = Budget(attempts=1, cost=100)
    watching.flow.stages[Stage.VERIFY].always(Outcome.FAILED)
    return watching


def overspent_at_make():
    """A model at Make spends more than the budget: the work stops at Make."""
    watching = Watching()
    flow = watching.flow
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="write"))
    flow.model.script = lambda placed: Reply(flow.model_actor, "code", cost=101)
    return watching


def secret_at_verify():
    """Verify's line holds a secret's shape, so the record refuses it, and the work stops."""
    watching = Watching()
    _, value = SECRET_SAMPLES[0]
    watching.flow.stages[Stage.VERIFY].script = lambda given: Returned(
        Outcome.DONE, f"checked {value}"
    )
    return watching


STOPPED = {
    "the budget, at Make": (budget_at_make, Stage.MAKE),
    "the budget, at Verify": (budget_at_verify, Stage.VERIFY),
    "a model overspent, at Make": (overspent_at_make, Stage.MAKE),
    "a secret's shape, at Verify": (secret_at_verify, Stage.VERIFY),
}


def stopped(how):
    make, stage = STOPPED[how]
    watching = make()
    step = watching.run()
    assert step.kind is StepKind.STOPPED, step
    [stop] = watching.flow.of(Stopped)
    assert stop.stage is stage
    return watching


@pytest.mark.parametrize("how", STOPPED)
def test_stopped_work_after_make_is_closed_by_the_warden_where_it_stands(how, close):
    watching = stopped(how)
    flow = watching.flow
    assert close(record=flow.record) == STORED
    [entry] = flow.of(Closed)
    [stop] = flow.of(Stopped)
    assert (entry.stage, entry.round) == (stop.stage, stop.round)


@pytest.mark.parametrize("how", STOPPED)
def test_the_close_takes_stopped_work_to_watch_and_report_which_deletes_its_branches(how, close):
    watching = stopped(how)
    flow = watching.flow
    stood = flow.of(Stopped)[0].stage
    lines_before = {stage: lines_at(flow, stage) for stage in Stage}
    close(record=flow.record)
    assert watching.run().kind is StepKind.FINISHED
    assert lines_at(flow, stood) == lines_before[stood]
    [release] = lines_at(flow, Stage.RELEASE)
    assert (release.outcome, release.line) == (Outcome.NOTHING_NEEDED, CLOSED)
    [line] = watching.lines()
    assert (line.outcome, line.line) == (Outcome.DONE, deleted(flow))


def test_verifys_line_from_the_budgets_stop_stays_the_only_one():
    """The stop at Make accounted for Verify already, so the close adds no second line there."""
    watching = stopped("the budget, at Make")
    flow = watching.flow
    [verify] = lines_at(flow, Stage.VERIFY)
    flow.record.add(Closed(work=flow.work, stage=Stage.MAKE, round=1, by=flow.warden, at=flow.now))
    assert watching.run().kind is StepKind.FINISHED
    assert lines_at(flow, Stage.VERIFY) == [verify]


def test_work_stopped_at_watch_and_report_is_closed_and_the_stage_runs_again(close):
    watching = Watching()
    flow = watching.run_to(Stage.WATCH_AND_REPORT)
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.WATCH_AND_REPORT,
            round=1,
            by=flow.instance,
            at=flow.now,
            reason="made up",
        )
    )
    assert flow.step().kind is StepKind.STOPPED
    assert close(record=flow.record) == STORED
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert line.line == deleted(flow)


@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE])
def test_stopped_work_before_make_is_refused_by_name(stage, close):
    watching = Watching()
    flow = watching.run_to(stage)
    flow.record.add(
        Stopped(work=flow.work, stage=stage, round=1, by=flow.instance, at=flow.now, reason="x")
    )
    answer = close(record=flow.record)
    assert answer.taken is Taken.REFUSED
    assert answer.reason == f"{Refusal.CANT_CLOSE.value}: {CantClose.STOPPED.value}"
    assert flow.of(Closed) == []
