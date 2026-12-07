"""A record with two stops: the work is stopped by the first, whatever its stage and round
(rule 35)."""

from sds.orchestrator.entries import Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage


def stop(flow, stage, reason):
    return Stopped(
        work=flow.work, stage=stage, round=1, by=flow.instance, at=flow.now, reason=reason
    )


def test_the_work_is_stopped_by_the_first_stop(flow, stuck):
    stuck()
    first = stop(flow, Stage.RELEASE, "the first stop")
    flow.record.add(first)
    flow.record.add(stop(flow, Stage.VERIFY, "the second stop"))
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    assert place.stopped == first
