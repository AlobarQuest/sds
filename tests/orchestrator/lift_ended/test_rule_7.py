"""Rule 7, the Warden's lift of held work: the lift adds one `Lifted`
and no approval, answer, or directive, and the work's ended run after it adds only its line."""

from sds.orchestrator.entries import Lifted, StageLine


def test_rule_7_the_lift_of_closed_held_work_adds_only_a_lifted(closed_held, flow, lift):
    before = list(flow.record.kept)
    lift()
    after = flow.record.kept
    assert after[: len(before)] == before
    [added] = after[len(before) :]
    assert type(added) is Lifted


def test_rule_7_the_ended_run_after_the_lift_adds_only_its_line(closed_held, flow, lift):
    lift()
    before = len(flow.record.kept)
    closed_held.run()
    assert [type(entry) for entry in flow.record.kept[before:]] == [StageLine]
