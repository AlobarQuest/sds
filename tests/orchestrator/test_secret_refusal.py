"""The conveyor stops work whose entry the record refuses for holding a secret's shape.

Each secret's shape comes from `sds.record.secret_samples`, joined from pieces when the tests run.
No assertion here shows one: a reason is checked for shapes before it's compared with text.
"""

import pytest

from sds.checks.secret_shapes import kinds_in
from sds.orchestrator.calls import ModelCall, ModuleCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, Outcome, Replied, Stopped
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from sds.record.errors import SecretInEntryError
from sds.record.rows import row_of
from sds.record.secret_samples import SECRET_SAMPLES
from sds.record.secret_screen import texts_in
from tests.orchestrator.conftest import InMemoryRecord

SHAPES = range(len(SECRET_SAMPLES))
KIND, VALUE = SECRET_SAMPLES[2]


def shape_id(number):
    return f"{SECRET_SAMPLES[number][0]}, {number}"


def holds_a_shape(flow):
    return any(kinds_in(text) for entry in flow.record.kept for text in texts_in(row_of(entry)))


def run_without_showing(flow):
    """Run the flow. A raise is reported by its type alone: its frames hold the secret."""
    __tracebackhide__ = True
    try:
        return flow.run()
    except Exception as error:
        raise AssertionError(f"it raised {type(error).__name__}") from None


def stopped_for(flow, kind, says):
    """The work is stopped with a reason that names what held a shape and its kind. Nothing kept
    holds a shape."""
    step = run_without_showing(flow)
    assert step.kind is StepKind.STOPPED
    assert kinds_in(step.reason) == []
    assert not holds_a_shape(flow)
    [stopped] = flow.of(Stopped)
    assert stopped.reason == step.reason
    assert step.reason == f"{says} holds a secret's shape: {kind}"


def asks_no_station_again(flow):
    asked = [len(station.placed) for station in (flow.person, flow.model, flow.module)]
    step = flow.step()
    assert step.kind is StepKind.STOPPED
    assert [len(station.placed) for station in (flow.person, flow.model, flow.module)] == asked


@pytest.mark.parametrize("shape", SHAPES, ids=shape_id)
def test_a_models_reply_that_holds_a_secret_stops_the_work(flow, shape):
    kind, value = SECRET_SAMPLES[shape]
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
    flow.model.script = lambda placed: Reply(flow.model_actor, data=f"here {value}", cost=1)
    stopped_for(flow, kind, "the reply to write")
    assert flow.of(Replied) == []
    assert len(flow.model.placed) == 1
    asks_no_station_again(flow)


def test_a_modules_reply_that_holds_a_secret_stops_the_work(flow):
    flow.stages[Stage.MAKE].calls_then_done(ModuleCall(name="build", ask="?", module="module-1"))
    flow.module.script = lambda placed: Reply(flow.module_actor, data=f"built {VALUE}")
    stopped_for(flow, KIND, "the reply to build")
    assert flow.of(Replied) == []
    asks_no_station_again(flow)


def test_a_stages_line_that_holds_a_secret_stops_the_work(flow):
    flow.stages[Stage.MAKE].script = lambda given: Returned(Outcome.DONE, f"done {VALUE}")
    stopped_for(flow, KIND, "the line from Make")
    assert [line for line in flow.lines() if line[0] is Stage.MAKE] == []
    asks_no_station_again(flow)


def test_a_call_that_holds_a_secret_stops_the_work_before_any_station_is_asked(flow):
    call = ModuleCall(name="build", ask=f"use {VALUE}", module="module-1")
    flow.stages[Stage.MAKE].calls_then_done(call)
    stopped_for(flow, KIND, "the call build at Make")
    assert flow.of(Called) == []
    assert flow.module.placed == []
    asks_no_station_again(flow)


def test_a_reason_for_stopping_that_holds_a_secret_is_replaced_by_one_that_names_the_kinds(flow):
    # The call's name holds the shape, so the reason that names the call is refused too.
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name=f"write {VALUE}", ask="?"))
    stopped_for(flow, KIND, "the reason for stopping")
    assert flow.of(Called) == []
    assert flow.model.placed == []
    asks_no_station_again(flow)


class RefusingEveryStop(InMemoryRecord):
    """Refuses every `Stopped` for a secret, as if the work's own id held one."""

    def screen(self, entry):
        if isinstance(entry, Stopped):
            raise SecretInEntryError(f"Stopped holds a secret's shape: {KIND}", (KIND,))
        super().screen(entry)


def test_work_that_cant_be_stopped_for_a_secret_raises_and_keeps_nothing_more(flow):
    flow.record = RefusingEveryStop()
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
    flow.model.script = lambda placed: Reply(flow.model_actor, data=f"here {VALUE}", cost=1)
    flow.run_to(Stage.MAKE)
    flow.step()
    before = list(flow.record.kept)
    with pytest.raises(SecretInEntryError):
        flow.step()
    assert flow.record.kept == before
    assert not holds_a_shape(flow)


class RefusingWithNoKind(InMemoryRecord):
    def screen(self, entry):
        if isinstance(entry, Replied):
            raise SecretInEntryError("Replied holds a secret's shape")
        super().screen(entry)


def test_a_refusal_that_names_no_kind_raises_and_stops_nothing(flow):
    flow.record = RefusingWithNoKind()
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
    flow.run_to(Stage.MAKE)
    flow.step()
    with pytest.raises(SecretInEntryError):
        flow.step()
    assert flow.of(Stopped) == []


class RefusingWithKindsOnlyInTheMessage(InMemoryRecord):
    def screen(self, entry):
        if isinstance(entry, Replied):
            raise SecretInEntryError(f"Replied holds a secret's shape: {KIND}")
        super().screen(entry)


def test_the_kinds_are_read_from_the_refusals_field_and_not_its_message(flow):
    flow.record = RefusingWithKindsOnlyInTheMessage()
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
    flow.run_to(Stage.MAKE)
    flow.step()
    with pytest.raises(SecretInEntryError):
        flow.step()
    assert flow.of(Stopped) == []


class RefusingWithKindsAndAMessageThatNamesNone(InMemoryRecord):
    def screen(self, entry):
        if isinstance(entry, Replied):
            raise SecretInEntryError("Replied holds something", (KIND,))
        super().screen(entry)


def test_a_refusals_field_names_the_kinds_in_the_reason(flow):
    flow.record = RefusingWithKindsAndAMessageThatNamesNone()
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
    flow.run_to(Stage.MAKE)
    flow.step()
    assert KIND in flow.step().reason


class RefusingWithKinds(InMemoryRecord):
    def __init__(self, kinds):
        super().__init__()
        self.kinds = kinds

    def screen(self, entry):
        if isinstance(entry, Replied):
            raise SecretInEntryError("Replied holds a secret's shape", self.kinds)
        super().screen(entry)


def test_only_the_known_kinds_of_a_refusal_reach_the_reason(flow):
    flow.record = RefusingWithKinds((VALUE, KIND))
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
    flow.run_to(Stage.MAKE)
    flow.step()
    step = flow.step()
    assert step.reason == f"the reply to write holds a secret's shape: {KIND}"
    assert VALUE not in step.reason


def test_a_refusal_whose_kinds_are_all_unknown_raises_and_stops_nothing(flow):
    flow.record = RefusingWithKinds((VALUE,))
    flow.stages[Stage.MAKE].calls_then_done(ModelCall(name="write", ask="?"))
    flow.run_to(Stage.MAKE)
    flow.step()
    with pytest.raises(SecretInEntryError):
        flow.step()
    assert flow.of(Stopped) == []
