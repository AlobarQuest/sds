"""Rule 7 at Decide: only the client approves. A reply to the client's call, from the person
station, isn't an approval, and nothing but a person at the client's answer is."""

import pytest

from sds.decide.stage import ReplyIsNotAnApprovalError
from sds.intake.answers import STORED
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Replied, StageLine, Stopped
from sds.orchestrator.stages import Stage


def decide_lines(flow):
    return [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]


def test_rule_7_the_person_stations_reply_to_the_call_is_not_an_approval(flow, deciding):
    deciding.to_decide()
    flow.person.script = lambda placed: Reply(by=flow.client, data="approve")
    flow.step()
    assert flow.step().kind is StepKind.REPLIED
    assert isinstance(deciding.raised(), ReplyIsNotAnApprovalError)
    assert decide_lines(flow) == []
    assert flow.stages[Stage.MAKE].given == []


def test_rule_7_the_clients_answer_after_a_reply_is_still_the_approval(flow, deciding):
    """A reply came first and the client's answer later: the line comes from the answer."""
    deciding.to_decide()
    flow.person.script = lambda placed: Reply(by=flow.client, data="approve")
    flow.step()
    flow.step()
    assert [entry.stage for entry in flow.of(Replied)] == [Stage.PROPOSE, Stage.DECIDE]
    assert deciding.answer() == STORED
    flow.step()
    [line] = decide_lines(flow)
    assert line.outcome is Outcome.DONE


def test_rule_7_the_wardens_reply_to_the_clients_call_stops_the_work(flow, deciding):
    deciding.to_decide()
    flow.person.script = lambda placed: Reply(by=flow.warden, data="approve")
    flow.step()
    assert flow.step().kind is StepKind.STOPPED
    assert len(flow.of(Stopped)) == 1
    assert decide_lines(flow) == []


@pytest.mark.parametrize(
    "kind", [kind for kind in ActorKind if kind is not ActorKind.PERSON_AT_THE_CLIENT]
)
def test_rule_7_an_answer_by_anyone_but_a_person_at_the_client_cant_be_an_entry(
    flow, deciding, kind
):
    deciding.to_decide()
    with pytest.raises(ValueError, match="can't be by"):
        deciding.answered(by=Actor(kind, "someone"))
