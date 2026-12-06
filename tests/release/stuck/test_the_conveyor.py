"""On the conveyor, GitHub's own refusal of the write adds one stuck entry, by the instance, naming
the call whose reply holds the refusal, and the step says the work is stuck."""

from sds.modules.github.write_answers import Why
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import StageLine, Stuck
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import try_name
from sds.release.stage import PUT
from tests.release.conftest import ANSWERS

REFUSED = ANSWERS[f"refused: {Why.GITHUB.name}"]


def test_a_refusal_adds_one_stuck_entry_naming_the_reply(releasing):
    releasing.answer = REFUSED
    flow = releasing.to_the_reply()
    step = flow.step()
    [stuck] = flow.of(Stuck)
    [replied] = releasing.replies()
    assert (stuck.work, stuck.stage, stuck.round) == (flow.work, Stage.RELEASE, 1)
    assert (stuck.call_name, replied.call_name) == (PUT, PUT)
    assert stuck.by == flow.instance
    assert (step.kind, step.reason) == (StepKind.STUCK, stuck.said)
    assert step.alert


def test_no_line_is_written_for_releases_round(releasing):
    releasing.answer = REFUSED
    flow = releasing.to_the_reply()
    flow.step()
    assert [line for line in flow.of(StageLine) if line.stage is Stage.RELEASE] == []


def test_a_refusal_on_a_later_try_names_the_later_call(releasing):
    releasing.answer_by_try = {1: ANSWERS["couldn't check"], 2: REFUSED}
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    [stuck] = flow.of(Stuck)
    assert stuck.call_name == try_name(PUT, 2)
    assert len(flow.module.placed) == 2
