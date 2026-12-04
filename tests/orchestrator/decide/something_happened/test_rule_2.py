"""Rule 2 at Decide, for work that came in because something happened: when nothing covers the
kind, the client is asked as for work they asked for, and every wait on that call is an alert."""

from datetime import timedelta

from sds.decide.stage import APPROVAL_CALL
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Called, StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.decide.conftest import OTHER_KIND, THE_MEMBER, Reads, directive, known


def test_rule_2_nothing_covering_the_kind_calls_the_client_and_each_wait_alerts(happening):
    flow = happening.to_decide(Reads((THE_MEMBER, known([directive(OTHER_KIND)]))))
    assert flow.step().kind is StepKind.RAN
    [called] = [entry for entry in flow.of(Called) if entry.stage is Stage.DECIDE]
    assert called.call == PersonCall(
        name=APPROVAL_CALL, ask=called.call.ask, of=ActorKind.PERSON_AT_THE_CLIENT
    )
    assert "proposal version 1" in called.call.ask
    for minutes in (1, 30, 300):
        flow.now = flow.start + timedelta(minutes=minutes)
        step = flow.step()
        assert (step.kind, step.alert) == (StepKind.WAITING, True)
    assert [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE] == []
    assert flow.stages[Stage.MAKE].given == []
