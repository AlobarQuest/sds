"""Rule 37, Make for a change's model loop: a model's work has a budget, and the record holds every
send's spend. Each case runs Make for a change on the conveyor, through the real model loop, with a
scripted model and the fake landlord and GitHub module, under a budget of 3 attempts and a cost of
100: a send that crashes before its cost is settled, a reply that costs more than its send was
allowed, a reply whose cost can't be read, and a restart after a send was settled.
"""

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.attempt import Ended, read_ended
from sds.make.model_loop import ModelLoop
from sds.modules.model_station.contract import ModelAnswer, Said
from sds.orchestrator.conveyor import StationRaisedError, StepKind
from sds.orchestrator.entries import ModelSendStarted, ModelSent, Replied, Stopped
from sds.orchestrator.place import where_it_stands
from tests.make.change.conftest import DONE, WRITE, ChangeFlow, Model

COST = 100


class CrashesAfterSending(Model):
    """Reaches the vendor, then raises before the loop hears what the send cost."""

    def send(self, conversation, *, most_cost=None):
        super().send(conversation, most_cost=most_cost)
        raise RuntimeError("the instance stopped")


class CostUnread(Model):
    def send(self, conversation, *, most_cost=None):
        super().send(conversation, most_cost=most_cost)
        return ModelAnswer(Said.COULDNT_CHECK, 0, reason="no usage", cost_unread=True)


def restarted(flow, model):
    """The flow after a restart: a new model loop, which holds nothing in memory."""
    flow.model = ModelLoop(
        flow.model_actor,
        model,
        flow.modules[SECRET_STORE],
        flow.record,
        stop=flow.stop,
        clock=lambda: flow.now,
        sleep=lambda s: None,
    )
    return flow


def cost_counted(flow):
    place = where_it_stands(flow.work, flow.record.kept)
    assert place is not None
    return place.cost


def of(flow, kind):
    return [entry for entry in flow.record.kept if isinstance(entry, kind)]


def run_to_the_end(flow, steps=20):
    for _ in range(steps):
        step = flow.step()
        if step.kind is StepKind.STOPPED:
            return step
    raise AssertionError("the work didn't stop")


def test_rule_37_a_send_that_crashes_before_its_cost_is_settled_counts_its_most_cost():
    flow = ChangeFlow(CrashesAfterSending(WRITE))
    with pytest.raises(StationRaisedError):
        flow.run_at_make()

    assert [(each.number, each.most_cost) for each in of(flow, ModelSendStarted)] == [(1, COST)]
    assert of(flow, ModelSent) == []
    assert cost_counted(flow) == COST

    after = Model(DONE)
    step = run_to_the_end(restarted(flow, after))

    assert after.sent == []
    assert cost_counted(flow) == COST
    assert (step.alert, len(of(flow, Stopped))) == (True, 1)


def test_rule_37_a_reply_over_its_most_cost_is_counted_in_full_and_stops_the_work():
    flow = ChangeFlow(Model(WRITE, cost=COST + 50)).run_at_make()

    assert [(each.number, each.cost) for each in of(flow, ModelSent)] == [(1, COST + 50)]
    assert [
        read_ended(each.reply.data) for each in of(flow, Replied) if each.by == flow.model_actor
    ] == [Ended.OVERSPENT]
    assert flow.landlord.writes == []
    step = run_to_the_end(flow)
    assert (step.alert, cost_counted(flow)) == (True, COST + 50)


def test_rule_37_a_reply_whose_cost_cannot_be_read_counts_its_most_cost_and_stops_the_work():
    flow = ChangeFlow(CostUnread(WRITE)).run_at_make()

    assert [(each.number, each.cost) for each in of(flow, ModelSent)] == [(1, COST)]
    step = run_to_the_end(flow)
    assert (step.alert, cost_counted(flow)) == (True, COST)
    assert flow.landlord.started == [1]


def test_rule_37_a_restart_does_not_send_again_an_attempt_whose_send_is_in_the_record():
    flow = ChangeFlow(Model(WRITE, cost=4))
    flow.landlord.write_files = _raises
    with pytest.raises(StationRaisedError):
        flow.run_at_make()

    after = Model(DONE, cost=2)
    restarted(flow, after).step()

    assert after.sent == []
    [replied] = [each for each in of(flow, Replied) if each.by == flow.model_actor]
    assert (read_ended(replied.reply.data), replied.reply.cost) == (Ended.CUT_SHORT, 4)
    assert cost_counted(flow) == 4


def _raises(**named):
    raise RuntimeError("the landlord's station broke")
