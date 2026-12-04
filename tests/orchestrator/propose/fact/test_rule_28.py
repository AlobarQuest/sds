"""Rule 28 for work a fact starts, at Propose: the conveyor only reads the member's record, and only
adds to the work's record."""

from sds.orchestrator.entries import Proposed
from sds.orchestrator.stages import Stage


def test_rule_28_the_member_s_record_is_read_and_never_added_to(fact_flow):
    # The reader raises an assertion if `add` is called.
    fact_flow.run_to(Stage.DECIDE)
    assert fact_flow.members.read


def test_rule_28_the_work_s_record_is_only_added_to(fact_flow):
    before = list(fact_flow.record.kept)
    fact_flow.step()
    assert fact_flow.record.kept[: len(before)] == before
    assert [type(entry) for entry in fact_flow.record.kept[len(before) :]] == [Proposed]
