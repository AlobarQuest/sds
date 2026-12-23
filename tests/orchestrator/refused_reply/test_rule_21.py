"""Rule 21, for a station off the loop, which keeps a reply until the record has dealt with it: a
refused reply stops the work once, however many passes follow, and the Warden's retry after it asks
the station again. A reply whose entry, or whose stop, couldn't be added is given again, and its
call isn't made twice."""

from dataclasses import replace

import pytest

from sds.checks.secret_shapes import kinds_in
from sds.instance.off_the_loop import Background, StationOffTheLoop
from sds.intake.answers import STORED
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Replied, Stopped
from sds.orchestrator.stages import Stage
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.conftest import Flow
from tests.orchestrator.retry_after_the_end.conftest import Stopping

KIND, VALUE = SECRET_SAMPLES[2]
PASSES = 5
GOOD = Reply(by=Flow.module_actor, data="a reply")
# Each reply the record can't hold, and what its stop says of it.
REFUSED = {
    "it breaks the call's contract": (
        replace(GOOD, deleted=("not-named",)),
        "the reply to read is refused: it deleted something the call doesn't name",
    ),
    "it holds a secret's shape": (
        replace(GOOD, data=f"here {VALUE}"),
        f"the reply to read holds a secret's shape: {KIND}",
    ),
}


class OneCallOut:
    """Work whose Propose has asked a module off the loop. `finish` lets the call reply."""

    def __init__(self, flow, reply):
        self.flow = flow
        self.waiting = []
        flow.stages[Stage.PROPOSE].calls_then_done(
            ModuleCall(name="read", ask="?", module="module-1")
        )
        flow.module.script = lambda asked: reply
        flow.modules["module-1"] = StationOffTheLoop(
            flow.module, Background(start=self.waiting.append, grace=0)
        )
        assert flow.run().kind is StepKind.WAITING

    def finish(self):
        self.waiting.pop()()

    def end(self, ends):
        by = self.flow.client if ends is Cancelled else self.flow.warden
        self.flow.record.add(
            ends(work=self.flow.work, stage=Stage.PROPOSE, round=1, by=by, at=self.flow.now)
        )

    def fails_once_to_add(self, kind):
        """The record's next add of an entry of `kind` raises, and adds nothing."""
        real = self.flow.record.add

        def add(entry):
            if type(entry) is kind:
                self.flow.record.add = real
                raise ConnectionError("made-up")
            real(entry)

        self.flow.record.add = add


@pytest.mark.parametrize("ends", [Cancelled, Closed])
@pytest.mark.parametrize("why", REFUSED)
def test_rule_21_ended_work_whose_late_reply_is_refused_stops_once(flow, ends, why):
    reply, reason = REFUSED[why]
    out = OneCallOut(flow, reply)
    out.end(ends)
    out.finish()

    kinds = {flow.step().kind for _ in range(PASSES)}

    assert kinds == {StepKind.CANCELLED if ends is Cancelled else StepKind.CLOSED}
    [stopped] = flow.of(Stopped)
    assert kinds_in(stopped.reason) == []
    assert stopped.reason == reason
    assert flow.of(Replied) == []
    assert (len(flow.module.placed), out.waiting) == (1, [])


def test_rule_21_the_wardens_retry_after_a_refused_reply_asks_again_and_succeeds():
    stopping = Stopping()
    station = stopping.watching.github
    stopping.flow.modules[GITHUB] = StationOffTheLoop(station, Background(start=lambda run: run()))
    stopping.stop()
    assert stopping.asked == [stopping.refused]

    assert stopping.retry() == STORED

    assert stopping.watching.run().kind is StepKind.FINISHED
    assert stopping.asked == [stopping.refused] * 2
    assert len(stopping.stops()) == 1


def test_rule_21_a_reply_whose_entry_couldnt_be_added_is_given_again(flow):
    out = OneCallOut(flow, GOOD)
    out.finish()
    out.fails_once_to_add(Replied)
    with pytest.raises(ConnectionError):
        flow.step()
    assert flow.of(Replied) == []

    assert flow.step().kind is StepKind.REPLIED

    [replied] = flow.of(Replied)
    assert replied.reply == GOOD
    assert (len(flow.module.placed), out.waiting) == (1, [])


@pytest.mark.parametrize("why", REFUSED)
def test_rule_21_a_refused_reply_whose_stop_couldnt_be_added_is_given_again(flow, why):
    reply, reason = REFUSED[why]
    out = OneCallOut(flow, reply)
    out.finish()
    out.fails_once_to_add(Stopped)
    with pytest.raises(ConnectionError):
        flow.step()
    assert flow.of(Stopped) == []

    step = flow.step()

    assert (step.kind, step.reason) == (StepKind.STOPPED, reason)
    assert len(flow.of(Stopped)) == 1
    assert (len(flow.module.placed), out.waiting) == (1, [])
