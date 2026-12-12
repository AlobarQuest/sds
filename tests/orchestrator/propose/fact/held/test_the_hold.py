"""The hold check at Propose comes after the version limit's: past the limit, the limit's reason
ends the work, held or not, and the holds aren't read; under every limit, a held update ends it
with the hold's reason. The holds read are the work's member's."""

from sds.orchestrator.entries import StageLine
from sds.orchestrator.kind_of_work import WHY_PROPOSE_ENDS_THE_WORK, WhyProposeEndsTheWork
from sds.orchestrator.stages import Stage
from tests.orchestrator.propose.fact.conftest import LimitsReader, below
from tests.orchestrator.propose.fact.held.conftest import (
    HELD,
    THE_MEMBER_NAME,
    HoldsReader,
    RaisingHolds,
    an_update,
    hold,
    updating_to,
)


def why_propose_ends_it(flow):
    flow.step()
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.PROPOSE]
    return WHY_PROPOSE_ENDS_THE_WORK.read(line.facts)


def test_past_the_limit_and_held_gives_the_limit_s_reason_and_reads_no_hold(fact_flow):
    updating_to(fact_flow, HELD)
    fact_flow.version_limits = LimitsReader(below("41.0.0"))
    fact_flow.held_updates = RaisingHolds(ConnectionError("never read"))
    assert why_propose_ends_it(fact_flow) is WhyProposeEndsTheWork.THE_CLIENTS_VERSION_LIMIT
    assert fact_flow.held_updates.read == []


def test_held_and_under_every_limit_gives_the_hold_s_reason(fact_flow):
    hold(fact_flow)
    updating_to(fact_flow, HELD)
    fact_flow.version_limits = LimitsReader(below("42.0.0"))
    assert why_propose_ends_it(fact_flow) is WhyProposeEndsTheWork.THE_UPDATE_IS_HELD


def test_the_holds_read_are_the_work_s_member_s(fact_flow):
    hold(fact_flow)
    updating_to(fact_flow, HELD)
    fact_flow.held_updates = HoldsReader(an_update())
    fact_flow.step()
    assert fact_flow.held_updates.read == [THE_MEMBER_NAME]
