"""Nothing reads a member's footprint Release part before this round's write landed: a stand-in
Release stage with no write reply runs as before."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from tests.orchestrator.release_part.conftest import Reader, ReadingFlow, never_asked


def test_a_stand_in_release_stage_with_no_write_reply_runs_as_before_with_no_read():
    reader = Reader(never_asked)
    flow = ReadingFlow(reader)
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert (Stage.RELEASE, 1, Outcome.DONE) in flow.lines()
    assert reader.asked == []


def test_with_no_reader_joined_a_stand_in_release_stage_runs_as_before():
    flow = ReadingFlow()
    assert flow.run_accepted().kind is StepKind.FINISHED
