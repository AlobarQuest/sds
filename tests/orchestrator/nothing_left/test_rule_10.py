"""Rule 10: the acceptances. The rounds before a rebuilt round with nothing left to change hold
their door's acceptance; that round holds none, of either door's kind."""

import pytest

from sds.orchestrator.entries import Accepted, AcceptedAsTheSameChange, AcceptedByCheck
from sds.orchestrator.kind_of_work import Door
from tests.orchestrator.nothing_left.conftest import DOORS, acceptances_in, nothing_left_in

BEFORE = {
    Door.SOMEONE_ASKED: [Accepted, AcceptedAsTheSameChange],
    Door.SOMETHING_HAPPENED: [AcceptedByCheck, AcceptedByCheck],
}


@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_rule_10_the_rounds_before_hold_their_doors_acceptance(flow, door):
    nothing_left_in(flow, door, 3)
    flow.run_accepted()
    kinds = [type(entry) for round in (1, 2) for entry in acceptances_in(flow, round)]
    assert kinds == BEFORE[door]


@pytest.mark.parametrize("last", [2, 3], ids=["round 2", "round 3"])
@pytest.mark.parametrize("door", DOORS, ids=lambda one: one.name)
def test_rule_10_the_round_with_nothing_left_holds_no_acceptance(flow, door, last):
    nothing_left_in(flow, door, last)
    flow.run_accepted()
    assert acceptances_in(flow, last) == []
