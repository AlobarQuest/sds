"""Release reads the member's footprint Release part on every step, for work whose first entry
names its member. Work with none, as in the shared flow, reads no part: Release's own stage
refuses it by name. A stand-in Release stage runs as before, with or without a reader."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from tests.orchestrator.release_part.conftest import Reader, ReadingFlow, never_asked


def test_work_with_no_first_entry_reads_no_part_and_a_stand_in_release_stage_runs_as_before():
    reader = Reader(never_asked)
    flow = ReadingFlow(reader)
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert (Stage.RELEASE, 1, Outcome.DONE) in flow.lines()
    assert reader.asked == []


def test_with_no_reader_joined_a_stand_in_release_stage_runs_as_before():
    flow = ReadingFlow()
    assert flow.run_accepted().kind is StepKind.FINISHED
