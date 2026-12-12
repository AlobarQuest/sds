"""Rule 11 for a held update at Propose: the line that ends the work is the instance's, as the
version limit's is."""

from sds.orchestrator.entries import StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.propose.fact.held.conftest import HELD, hold, updating_to


def test_rule_11_propose_s_line_for_a_held_update_is_by_the_instance(fact_flow):
    hold(fact_flow)
    updating_to(fact_flow, HELD)
    fact_flow.step()
    [line] = [entry for entry in fact_flow.of(StageLine) if entry.stage is Stage.PROPOSE]
    assert line.by == fact_flow.instance
