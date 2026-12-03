"""Where work that came to the Warden sits in the order of a step's answers.

A cancel, a stop, and finished work are answered before it; the Warden's stop is in
`test_rule_35.py`. It's answered before Propose's line and any call there.
"""

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import PersonCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Outcome, StageLine, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.came_to_the_warden.conftest import came_to_the_warden


def test_a_cancel_is_answered_first(flow, came):
    came()
    flow.record.add(
        Cancelled(work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.client, at=flow.now)
    )
    assert flow.step().kind is StepKind.CANCELLED


def test_a_stop_is_answered_first(flow, came):
    came()
    flow.record.add(
        Stopped(
            work=flow.work, stage=Stage.PROPOSE, round=1, by=flow.instance, at=flow.now, reason="r"
        )
    )
    assert flow.step().kind is StepKind.STOPPED


def test_it_holds_the_work_even_when_propose_has_a_line(flow):
    flow.run_to(Stage.PROPOSE)
    flow.step()
    [line] = [line for line in flow.of(StageLine) if line.stage is Stage.PROPOSE]
    assert line.outcome is Outcome.DONE
    flow.record.add(came_to_the_warden(flow))
    assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN
    assert flow.visits()[-1] == (Stage.PROPOSE, 1)


def test_it_holds_the_work_with_a_call_waiting_and_the_station_isnt_asked(flow):
    flow.stages[Stage.PROPOSE].calls_then_done(
        PersonCall(name="ask", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT)
    )
    flow.run_to(Stage.PROPOSE)
    flow.step()
    flow.record.add(came_to_the_warden(flow))
    assert flow.step().kind is StepKind.CAME_TO_THE_WARDEN
    assert flow.person.placed == []


def test_where_it_stands_names_the_entry_where_the_work_stands(flow, came):
    entry = came()
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.came_to_the_warden == entry


def test_where_it_stands_leaves_out_an_entry_where_the_work_no_longer_stands(flow):
    flow.run_to(Stage.DECIDE)
    flow.record.add(came_to_the_warden(flow))
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.came_to_the_warden is None
