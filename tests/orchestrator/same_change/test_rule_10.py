"""Rule 10 in a rebuilt round of work someone asked for: the client's acceptance of an earlier round
stands for the rebuilt one only when SDS's check finds the change the same (D-136). Otherwise the
client is asked again (D-139), and a line that doesn't say never reaches Release."""

import pytest

from sds.modules.github.same_change import Compared
from sds.orchestrator.accepting import CantAccept, refusal_to_accept
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import AcceptedAsTheSameChange
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.same_change.conftest import rebuilt_to_its_line, scripted_rebuild


def test_rule_10_the_same_change_needs_no_second_acceptance_by_the_client(rebuilding):
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.RELEASE, 2)


@pytest.mark.parametrize(
    "compared", [Compared.DIFFERENT, Compared.COULDNT_CHECK], ids=lambda one: one.name
)
def test_rule_10_a_change_not_found_the_same_asks_the_client_again(rebuilding, compared):
    flow = rebuilt_to_its_line(rebuilding, compared)
    assert flow.run().kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 2)
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert refusal_to_accept(place) is None


def test_rule_10_a_rebuilt_round_whose_line_says_nothing_of_the_change_never_reaches_release(flow):
    scripted_rebuild(flow, None)
    step = flow.run()
    assert step.kind is StepKind.REFUSED
    assert CantAccept.REBUILT_CHANGE_UNSAID.value in step.reason
    assert (Stage.RELEASE, 2) not in flow.visits()
    assert flow.of(AcceptedAsTheSameChange) == []
