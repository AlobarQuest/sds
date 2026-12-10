"""Rule 31 in a rebuilt round: when SDS's same-change check accepts the round, the record names the
acceptance as a machine's, by the instance, and never as a person's `Accepted` (D-136)."""

from sds.modules.github.same_change import Compared
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Accepted, AcceptedAsTheSameChange, AcceptedByCheck
from tests.orchestrator.same_change.conftest import rebuilt_to_its_line


def test_rule_31_the_same_change_is_accepted_as_a_machines_by_the_instance(rebuilding):
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    flow.step()
    [same] = flow.of(AcceptedAsTheSameChange)
    assert same.by == flow.instance
    assert same.by.kind is ActorKind.INSTANCE


def test_rule_31_no_persons_acceptance_is_recorded_for_the_round(rebuilding):
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    flow.run()
    assert [entry.round for entry in flow.of(Accepted)] == [1]
    assert flow.of(AcceptedByCheck) == []
