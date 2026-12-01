"""Rule 31, the conveyor's part: SDS's check at Verify is a machine's acceptance, never a person's.

That holds for work something happened to start, whatever approved it at Decide, and so also when
the client approved it.
"""

import pytest

from sds.orchestrator.actors import PEOPLE, ActorKind
from sds.orchestrator.entries import Accepted, AcceptedByCheck, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage


def something_happened(flow, approval):
    for stage, fact in (
        (Stage.INTAKE, DOOR.said(Door.SOMETHING_HAPPENED)),
        (Stage.DECIDE, APPROVED_BY.said(approval)),
    ):
        flow.stages[stage].script = lambda given, stage=stage, fact=fact: Returned(
            Outcome.DONE, f"{stage.value} was done", facts=(fact,)
        )


def test_rule_31_the_client_approved_but_sds_check_is_recorded_as_a_machines_acceptance(flow):
    something_happened(flow, Approval.THE_CLIENT)
    flow.run()
    (accepted,) = flow.of(AcceptedByCheck)
    assert accepted.by.kind is ActorKind.INSTANCE
    assert flow.of(Accepted) == []


@pytest.mark.parametrize("approval", Approval)
def test_rule_31_sds_check_is_never_recorded_as_a_persons_acceptance(flow, approval):
    something_happened(flow, approval)
    flow.run()
    acceptances = flow.of(AcceptedByCheck) + flow.of(Accepted)
    assert acceptances
    assert all(entry.by.kind not in PEOPLE for entry in acceptances)


def test_rule_31_the_clients_approval_at_decide_stays_the_clients(flow):
    """The approval is said as the client's; the acceptance that follows is the machine's."""
    something_happened(flow, Approval.THE_CLIENT)
    flow.run()
    (decide,) = [line for line in flow.of(StageLine) if line.stage is Stage.DECIDE]
    assert decide.facts == (APPROVED_BY.said(Approval.THE_CLIENT),)
    assert [type(entry) for entry in flow.record.kept].count(AcceptedByCheck) == 1
