"""D-153, at Make, Verify, and Release: a stop on work that had ended there is lifted by the
Warden's retry, and the work goes on to Watch and report without its stage run again; or the
Warden's second close ends the work where it stands. Both are read, and neither act adds one yet
(`test_rule_29.py`)."""

from dataclasses import replace

import pytest

from sds.instance.off_the_loop import Background, StationOffTheLoop
from sds.modules.github.branch_writer import round_branch
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Outcome, Stopped
from sds.orchestrator.place import lifting_retries
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import (
    ENDED_AT,
    ENDED_AT_IDS,
    close_at,
    deleted,
    ended_at,
    lines_at,
)
from tests.orchestrator.ended_then_stopped.conftest import place_of, retry, second_close, stop
from tests.orchestrator.watch_and_report.conftest import Watching

each_ending = pytest.mark.parametrize(("stage", "how"), ENDED_AT, ids=ENDED_AT_IDS)


@each_ending
def test_a_second_close_ends_the_work_where_it_stands(stage, how):
    watching = ended_at(stage, how)
    flow = watching.flow
    stop(flow)
    assert flow.step().kind is StepKind.STOPPED

    entry = second_close(flow)

    place = place_of(flow)
    assert (place.closed_again, place.stopped, place.stage) == (entry, None, stage)
    assert (place.closed is not None, place.cancelled is not None) == (
        how == "closed",
        how == "cancelled",
    )
    assert place.at_its_end
    kept = list(flow.record.kept)
    step = flow.step()
    assert (step.kind, step.alert) == (StepKind.CLOSED, False)
    assert flow.record.kept == kept
    assert flow.limits.past(place, flow.now + flow.limits.of(stage) * 10) is None
    branch = round_branch(flow.work_name(), 1)
    assert entry.account == f"Watch and report left the round branch {branch}"


@each_ending
def test_a_retry_lifts_the_stop_and_the_stage_doesnt_run_again(stage, how):
    watching = ended_at(stage, how)
    flow = watching.flow
    stop(flow)

    entry = retry(flow)

    assert lifting_retries(flow.record.entries(flow.work)) == (entry,)
    assert place_of(flow).stopped is None
    assert watching.run().kind is StepKind.FINISHED
    assert flow.stages[stage].given == []
    assert lines_at(flow, stage) == []
    [line] = watching.lines()
    assert (line.outcome, line.line) == (Outcome.DONE, deleted(flow))


@each_ending
def test_a_second_close_after_a_retry_lifted_the_stop_has_no_effect(stage, how):
    watching = ended_at(stage, how)
    flow = watching.flow
    stop(flow)
    retry(flow)
    second_close(flow)
    place = place_of(flow)
    assert (place.closed_again, place.stopped) == (None, None)
    assert watching.run().kind is StepKind.FINISHED


@each_ending
def test_a_retry_after_a_second_close_has_no_effect(stage, how):
    flow = ended_at(stage, how).flow
    stop(flow)
    entry = second_close(flow)
    retry(flow)
    assert place_of(flow).closed_again == entry
    assert flow.step().kind is StepKind.CLOSED


@each_ending
def test_a_second_close_with_no_stop_has_no_effect_before_watch_and_report(stage, how):
    """The work goes on to Watch and report by itself."""
    watching = ended_at(stage, how)
    second_close(watching.flow)
    assert place_of(watching.flow).closed_again is None
    assert watching.run().kind is StepKind.FINISHED


@pytest.mark.parametrize("stage", [Stage.MAKE, Stage.VERIFY, Stage.RELEASE])
def test_neither_has_an_effect_on_stopped_work_that_hadnt_ended(stage):
    flow = Watching().run_to(stage)
    entry = stop(flow)
    retry(flow)
    second_close(flow)
    place = place_of(flow)
    assert (place.stopped, place.ended, place.closed_again) == (entry, None, None)


def test_a_later_stop_before_watch_and_report_is_ended_by_a_second_close_of_its_number():
    """The first stop came before the close, which lifted it."""
    flow = Watching().run_to(Stage.MAKE)
    stop(flow)
    close_at(flow, Stage.MAKE)
    later = stop(flow, number=2)
    second_close(flow)
    assert place_of(flow).stopped == later
    entry = second_close(flow, number=2)
    assert place_of(flow).closed_again == entry


def a_refused_late_reply():
    """Work closed at Verify while its check's call is under way, whose late reply breaks the call's
    contract, so the conveyor stops the ended work at Verify."""
    watching = Watching()
    flow = watching.flow
    waiting = []
    flow.stages[Stage.VERIFY].calls_then_done(ModuleCall(name="check", ask="?", module="module-1"))
    flow.module.script = lambda asked: replace(
        Reply(by=flow.module_actor, data="a reply"), deleted=("not-named",)
    )
    flow.modules["module-1"] = StationOffTheLoop(
        flow.module, Background(start=waiting.append, grace=0)
    )
    watching.run_to(Stage.VERIFY)
    assert flow.run().kind is StepKind.WAITING
    close_at(flow, Stage.VERIFY)
    waiting.pop()()
    assert flow.step().kind is StepKind.STOPPED
    [stopped] = flow.of(Stopped)
    assert stopped.stage is Stage.VERIFY
    return watching


def test_a_retry_after_a_refused_late_reply_never_asks_the_call_again():
    watching = a_refused_late_reply()
    flow = watching.flow
    retry(flow)
    assert watching.run().kind is StepKind.FINISHED
    assert len(flow.module.placed) == 1
    assert [called.name for called in flow.of(Called) if called.stage is Stage.VERIFY] == ["check"]


def test_a_second_close_after_a_refused_late_reply_ends_the_work():
    watching = a_refused_late_reply()
    second_close(watching.flow)
    assert watching.run().kind is StepKind.CLOSED
    assert watching.lines() == []
