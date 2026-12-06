"""Rule 6: every stage is accounted for. When the client doesn't accept a round, Release and Watch
and report each say nothing was needed, naming the round, and the work finishes (D-132)."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved, Outcome
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage
from tests.orchestrator.not_accepted.conftest import ENDED, LATER, later_lines, not_accepted


def test_rule_6_release_and_watch_and_report_each_say_the_client_did_not_accept_the_round(flow):
    assert flow.run().kind is StepKind.WAITING
    not_accepted(flow)
    assert flow.run().kind is StepKind.FINISHED
    assert later_lines(flow) == [
        (Stage.RELEASE, 1, Outcome.NOTHING_NEEDED, ENDED),
        (Stage.WATCH_AND_REPORT, 1, Outcome.NOTHING_NEEDED, ENDED),
    ]


def test_rule_6_the_lines_name_the_round_the_client_did_not_accept(flow):
    flow.stages[Stage.VERIFY].script = lambda given: (
        Returned(Outcome.FAILED, "Verify failed")
        if given.round == 1
        else Returned(Outcome.DONE, "Verify was done")
    )
    assert flow.run().kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 2)
    not_accepted(flow)
    assert flow.run().kind is StepKind.FINISHED
    assert [line for *_, line in later_lines(flow)] == [
        "nothing was needed, because the client didn't accept round 2"
    ] * 2


def test_rule_6_the_steps_after_the_answer_are_one_move_then_finished(flow):
    flow.run()
    not_accepted(flow)
    steps = [flow.step() for _ in range(3)]
    assert [step.kind for step in steps] == [StepKind.MOVED, StepKind.FINISHED, StepKind.FINISHED]
    assert not [step for step in steps if step.alert]
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)


def test_rule_6_no_later_stage_or_station_is_called(flow):
    flow.run()
    stations = (flow.person, flow.model, flow.module)
    placed = [len(station.placed) for station in stations]
    not_accepted(flow)
    flow.run()
    assert all(flow.stages[stage].given == [] for stage in LATER)
    assert [len(station.placed) for station in stations] == placed


@pytest.mark.parametrize("kept", [1, 2])
def test_rule_6_a_retry_after_some_lines_were_added_adds_each_once(flow, kept):
    """A step that stopped after adding some of the lines, before the move, is safe to run again."""
    flow.run()
    not_accepted(flow)
    before = list(flow.record.kept)
    flow.step()
    added = flow.record.kept[len(before) :]
    assert [type(entry) for entry in added][-1] is Moved
    flow.record.kept = before + added[:kept]
    assert flow.run().kind is StepKind.FINISHED
    assert later_lines(flow) == [
        (Stage.RELEASE, 1, Outcome.NOTHING_NEEDED, ENDED),
        (Stage.WATCH_AND_REPORT, 1, Outcome.NOTHING_NEEDED, ENDED),
    ]
