"""D-150: a close that counts lifts every stop before it, and a stop after the close or the cancel
still shows. A cancel after a stop still has no effect."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.ended_after_make.conftest import cancel_at, close_at, ended_at
from tests.orchestrator.watch_and_report.conftest import Watching


def stop_at(flow, stage, reason):
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=stage,
            round=flow.visits()[-1][1],
            by=flow.instance,
            at=flow.now,
            reason=reason,
        )
    )


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def stopped_at_make():
    watching = Watching()
    watching.run_to(Stage.MAKE)
    stop_at(watching.flow, Stage.MAKE, "the first stop")
    return watching


def test_a_close_after_a_stop_counts_and_lifts_the_stop():
    watching = stopped_at_make()
    flow = watching.flow
    close_at(flow, Stage.MAKE)
    place = place_of(flow)
    assert place.closed is not None
    assert place.stopped is None
    assert watching.run().kind is StepKind.FINISHED


def test_a_close_lifts_every_stop_before_it():
    watching = stopped_at_make()
    flow = watching.flow
    stop_at(flow, Stage.VERIFY, "the second stop")
    close_at(flow, Stage.MAKE)
    assert place_of(flow).stopped is None


def test_a_stop_after_the_close_still_shows():
    watching = stopped_at_make()
    flow = watching.flow
    close_at(flow, Stage.MAKE)
    assert flow.step().kind is StepKind.MOVED
    stop_at(flow, Stage.WATCH_AND_REPORT, "the stop after the close")
    place = place_of(flow)
    assert place.closed is not None
    assert place.stopped is not None
    assert place.stopped.reason == "the stop after the close"
    step = flow.step()
    assert (step.kind, step.reason) == (StepKind.STOPPED, "the stop after the close")


def test_a_stop_after_a_cancel_still_shows():
    watching = ended_at(Stage.MAKE, "cancelled")
    flow = watching.flow
    stop_at(flow, Stage.MAKE, "the stop after the cancel")
    place = place_of(flow)
    assert place.cancelled is not None
    assert place.stopped is not None
    assert flow.step().kind is StepKind.STOPPED


def test_a_cancel_after_a_stop_still_has_no_effect():
    watching = stopped_at_make()
    flow = watching.flow
    cancel_at(flow, Stage.MAKE)
    place = place_of(flow)
    assert place.cancelled is None
    assert place.stopped is not None
    kept = list(flow.record.kept)
    assert flow.step().kind is StepKind.STOPPED
    assert flow.record.kept == kept
