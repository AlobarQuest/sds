"""Rule 28 for SDS's acceptance of the same change: the step only adds to the record. What it held
before stays as it was, in its order."""

from sds.modules.github.same_change import Compared
from sds.orchestrator.entries import AcceptedAsTheSameChange, Moved
from tests.orchestrator.same_change.conftest import rebuilt_to_its_line


def test_rule_28_the_step_adds_the_acceptance_and_the_move_and_changes_nothing(rebuilding):
    flow = rebuilt_to_its_line(rebuilding, Compared.THE_SAME)
    before = list(flow.record.kept)
    flow.step()
    assert flow.record.kept[: len(before)] == before
    assert [type(entry) for entry in flow.record.kept[len(before) :]] == [
        AcceptedAsTheSameChange,
        Moved,
    ]
