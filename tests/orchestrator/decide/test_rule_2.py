"""Rule 2 with the real Decide stage: while the client hasn't answered, every step waits and is an
alert; once the client has answered, no step alerts on that call."""

from datetime import timedelta

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage


def test_rule_2_every_step_while_the_client_hasnt_answered_waits_and_is_an_alert(flow, deciding):
    deciding.to_decide()
    assert flow.step().kind is StepKind.RAN
    for minutes in (1, 30, 300):
        flow.now = flow.start + timedelta(minutes=minutes)
        step = flow.step()
        assert (step.kind, step.alert) == (StepKind.WAITING, True)


def test_rule_2_once_the_client_has_answered_no_step_alerts_on_the_call(flow, deciding):
    deciding.to_decide()
    flow.step()
    flow.step()
    deciding.answer()
    steps = []
    while flow.visits()[-1][0] is not Stage.MAKE:
        steps.append(flow.step())
    assert [step.kind for step in steps] == [StepKind.RAN, StepKind.MOVED]
    assert not any(step.alert for step in steps)
