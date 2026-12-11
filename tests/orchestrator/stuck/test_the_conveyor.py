"""Where stuck work sits in the order of a step's answers, and how its place reads it.

A cancel, a close, a stop, and finished work are answered before it; the Warden's stop is in
`test_rule_35.py`. It's answered before Release runs, and no station is asked.
"""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Moved, Stopped, Stuck
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.stuck.conftest import REFUSAL, add_refusal, stuck_entry


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def closed(flow):
    return Closed(work=flow.work, stage=Stage.RELEASE, round=1, by=flow.warden, at=flow.now)


def test_its_step_says_so_and_names_the_call(flow, stuck):
    entry = stuck()
    step = flow.step()
    assert (step.kind, step.reason) == (StepKind.STUCK, entry.said)
    assert REFUSAL not in step.reason


def test_release_doesnt_run_and_no_station_is_asked(flow, stuck):
    stuck()
    for _ in range(3):
        flow.step()
    assert flow.stages[Stage.RELEASE].given == []
    assert (flow.person.placed, flow.model.placed, flow.module.placed) == ([], [], [])


def test_a_stop_is_answered_first(flow, stuck):
    stuck()
    flow.record.add(
        Stopped(
            work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="r"
        )
    )
    assert flow.step().kind is StepKind.STOPPED


def test_a_close_after_it_takes_effect(flow, stuck):
    stuck()
    flow.record.add(closed(flow))
    assert place_of(flow).closed == closed(flow)
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1][0] is Stage.WATCH_AND_REPORT


def test_where_it_stands_names_the_last_stuck_entry_where_the_work_stands(flow, stuck):
    stuck()
    add_refusal(flow, "merge again")
    later = stuck_entry(flow, "merge again")
    flow.record.add(later)
    assert place_of(flow).stuck == later


def test_where_it_stands_leaves_out_one_from_another_round(flow, stuck):
    stuck()
    flow.record.add(
        Moved(work=flow.work, stage=Stage.RELEASE, round=2, by=flow.instance, at=flow.now)
    )
    assert place_of(flow).stuck is None
    assert flow.of(Stuck) != []


def test_work_that_isnt_stuck_reads_none(flow):
    flow.run_to(Stage.RELEASE)
    assert place_of(flow).stuck is None
