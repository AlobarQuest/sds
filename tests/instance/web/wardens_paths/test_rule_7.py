"""Rule 7, the Warden's path's part: a close through the instance adds one `Closed`, and a lift one
`Lifted`, and nothing else. No approval, no answer, no directive, and nothing already in the record
changes."""

from sds.orchestrator.entries import Closed, Lifted


def test_rule_7_the_wardens_close_adds_only_a_closed(close, came, record):
    before = list(record.entries(came.work))
    assert close().json() == {"taken": "stored"}
    after = list(record.entries(came.work))
    assert after[: len(before)] == before
    [added] = after[len(before) :]
    assert type(added) is Closed


def test_rule_7_a_refused_close_adds_nothing(close, at_decide, record):
    before = list(record.entries(at_decide.work))
    assert close().json()["refusal"] == "CANT_CLOSE"
    assert list(record.entries(at_decide.work)) == before


def test_rule_7_the_wardens_lift_adds_only_a_lifted(lift, flow, held_work, record):
    before = list(record.entries(flow.work))
    assert lift().json() == {"taken": "stored"}
    after = list(record.entries(flow.work))
    assert after[: len(before)] == before
    [added] = after[len(before) :]
    assert type(added) is Lifted
