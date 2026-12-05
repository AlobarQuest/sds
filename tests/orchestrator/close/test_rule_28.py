"""Rule 28, the Warden's close: a close is only added, and nothing after it changes the record."""

from dataclasses import replace

from sds.orchestrator.conveyor import StepKind
from tests.orchestrator.close.conftest import closed


def test_rule_28_the_close_only_adds(flow, came, close):
    before = list(flow.record.kept)
    close()
    assert flow.record.kept[: len(before)] == before
    assert len(flow.record.kept) == len(before) + 1


def test_rule_28_the_same_close_again_adds_nothing(flow, came):
    flow.record.add(closed(flow))
    before = list(flow.record.kept)
    flow.record.add(replace(closed(flow), at=flow.now.replace(year=2027)))
    assert flow.record.kept == before


def test_rule_28_a_close_is_keyed_by_where_the_work_stands_with_no_name(flow):
    entry = closed(flow)
    assert (entry.key.kind, entry.key.round, entry.key.name) == ("Closed", 1, "")


def test_rule_28_stepping_closed_work_adds_nothing_and_removes_nothing(flow, came):
    flow.record.add(closed(flow))
    before = list(flow.record.kept)
    assert flow.step().kind is StepKind.CLOSED
    assert flow.record.kept == before
