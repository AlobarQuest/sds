"""Rule 7, the Warden's close: it adds a `Closed` and nothing else. No approval, no answer, no
directive, and nothing already in the record changes."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Closed


def test_rule_7_the_close_adds_only_a_closed(flow, came, close):
    before = list(flow.record.entries(flow.work))
    assert close() == STORED
    after = list(flow.record.entries(flow.work))
    assert after[: len(before)] == before
    [added] = after[len(before) :]
    assert type(added) is Closed


def test_rule_7_closed_work_gets_nothing_more_from_the_conveyor(flow, came, close):
    close()
    before = list(flow.record.entries(flow.work))
    for _ in range(3):
        flow.step()
    assert list(flow.record.entries(flow.work)) == before
