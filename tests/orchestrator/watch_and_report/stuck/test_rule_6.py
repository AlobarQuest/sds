"""Rule 6 on the conveyor: work stuck after its failed health check gets a `Stuck` entry at Watch
and report, by the instance, naming the reply that holds why; it stands stuck there, with no line,
no move, and no hold, and a step run again adds nothing (rule 21)."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held, Moved, Stuck
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.stuck.conftest import stuck_on_the

WAYS = ["revert", "head", "deploy"]


@pytest.mark.parametrize("way", WAYS)
def test_rule_6_the_conveyor_records_the_stuck_entry_at_watch_and_report(way):
    watching, name = stuck_on_the(way)
    flow = watching.flow
    kept = list(flow.record.kept)

    step = flow.step()

    [stuck] = flow.of(Stuck)
    assert (stuck.stage, stuck.round, stuck.by, stuck.call_name) == (
        Stage.WATCH_AND_REPORT,
        1,
        flow.orchestrator.instance,
        name,
    )
    place = where_it_stands(flow.work, flow.record.kept)
    assert place is not None
    assert place.stuck == stuck
    assert (step.kind, step.reason) == (StepKind.STUCK, stuck.said)
    assert flow.record.kept == kept
    assert watching.lines() == []
    assert flow.of(Held) == []
    assert flow.of(Moved)[-1].stage is Stage.WATCH_AND_REPORT
