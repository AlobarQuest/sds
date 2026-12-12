"""The end to end of a held update through the conveyor, on one record in memory and on PostgreSQL:
earlier work's change was rolled back and held, and new work a fact starts for the same dependency
and the same new version ends at Propose and finishes, with no proposal version and no alert. Once
the Warden lifts the hold, the same new work goes on past Propose (rule 36, D-156)."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome, Proposed, StageLine
from sds.orchestrator.kind_of_work import WHY_PROPOSE_ENDS_THE_WORK, WhyProposeEndsTheWork
from sds.orchestrator.stages import Stage
from tests.orchestrator.held_updates.conftest import lifted
from tests.orchestrator.propose.fact.conftest import FactFlow
from tests.orchestrator.propose.fact.held.conftest import EARLIER, HELD, hold, own, updating_to


def held_flow(work_list):
    flow = FactFlow(record=work_list)
    hold(flow)
    updating_to(flow, HELD)
    return flow


def test_new_work_for_a_held_update_ends_at_propose_and_finishes(work_list):
    flow = held_flow(work_list)
    assert flow.run().kind is StepKind.FINISHED
    assert own(flow, Proposed) == []
    [line] = [line for line in own(flow, StageLine) if line.stage is Stage.PROPOSE]
    assert line.outcome is Outcome.NOTHING_NEEDED
    assert WHY_PROPOSE_ENDS_THE_WORK.read(line.facts) is WhyProposeEndsTheWork.THE_UPDATE_IS_HELD
    assert {line.stage for line in own(flow, StageLine)} == set(Stage)


def test_once_the_hold_is_lifted_the_same_new_work_goes_past_propose(work_list):
    flow = held_flow(work_list)
    work_list.add(lifted(EARLIER))
    flow.run()
    [proposed] = own(flow, Proposed)
    dependency = proposed.version.dependency
    assert dependency is not None
    assert dependency.new == HELD
