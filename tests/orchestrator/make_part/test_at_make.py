"""At Make, the conveyor reads the member's footprint Make part on every step of work whose first
entry names its member, and passes it to the stage. No other stage reads it, and work whose first
entry names no member, as in the shared flow, reads none."""

from sds.orchestrator.conveyor import NO_MAKE_PARTS, StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import Flow
from tests.orchestrator.make_part.conftest import (
    EXPECTED,
    THE_MEMBER,
    THE_PART,
    MakingFlow,
    Reader,
    gives,
)
from tests.orchestrator.release_part.conftest import never_asked


def test_at_make_the_stage_is_given_the_members_make_part():
    reader = Reader(gives(THE_MEMBER, THE_PART))
    flow = MakingFlow(reader)
    flow.run_to(Stage.MAKE)
    assert flow.step().kind is StepKind.RAN
    assert [given.make_part for given in flow.given_at(Stage.MAKE)] == [THE_PART]
    assert reader.asked == [EXPECTED]


def test_no_stage_but_make_reads_the_make_part_or_is_given_one():
    reader = Reader(gives(THE_MEMBER, THE_PART))
    flow = MakingFlow(reader)
    assert flow.run_accepted().kind is StepKind.FINISHED
    at_make = flow.given_at(Stage.MAKE)
    assert at_make
    assert reader.asked == [EXPECTED] * len(at_make)
    for stage in Stage:
        if stage is not Stage.MAKE:
            assert all(given.make_part is None for given in flow.given_at(stage)), stage


def test_with_no_reader_joined_make_is_refused_by_name_and_nothing_is_added():
    flow = MakingFlow()
    flow.run_to(Stage.MAKE)
    kept = list(flow.record.kept)
    step = flow.step()
    assert (step.kind, step.reason) == (StepKind.REFUSED, NO_MAKE_PARTS)
    assert flow.record.kept == kept
    assert flow.given_at(Stage.MAKE) == []


def test_work_with_no_first_entry_reads_no_make_part():
    reader = Reader(never_asked)
    flow = Flow()
    flow.make_parts = reader
    assert flow.run_accepted().kind is StepKind.FINISHED
    assert reader.asked == []
    assert all(given.make_part is None for given in flow.stages[Stage.MAKE].given)
