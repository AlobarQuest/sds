"""At Watch and report, the conveyor reads the member's footprint Release part only for work Release
deployed in the round, and passes it to the stage for its read's address. With no reader joined,
that step is refused by name and adds nothing."""

from sds.orchestrator.conveyor import NO_RELEASE_PARTS, StepKind
from sds.record.member_entries import MemberName
from tests.orchestrator.release_part.conftest import Reader, never_asked
from tests.orchestrator.watch_and_report.conftest import COMMIT, Watching
from tests.release.after_the_merge.conftest import THE_MEMBER


def test_work_release_didnt_deploy_never_reads_the_footprint():
    watching = Watching()
    watching.run_to_watch_and_report().release_parts = Reader(never_asked)
    assert watching.run().kind is StepKind.FINISHED


def test_work_release_deployed_reads_the_part_for_its_own_member():
    watching = Watching(deployed=True)
    watching.reads = [COMMIT]
    assert watching.run().kind is StepKind.FINISHED
    assert set(watching.reader.asked) == {MemberName.of(THE_MEMBER)}


def test_work_release_deployed_with_no_reader_joined_deletes_then_is_refused_and_adds_nothing():
    watching = Watching(deployed=True)
    flow = watching.run_to_watch_and_report()
    flow.release_parts = None
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    kept = list(flow.record.kept)
    step = flow.step()
    assert (step.kind, step.reason) == (StepKind.REFUSED, NO_RELEASE_PARTS)
    assert flow.record.kept == kept


def raises(member):
    raise OSError("the footprint went away")


def test_a_part_that_cant_be_read_holds_back_the_read_and_never_the_deletes():
    """The deletes need no footprint, so they never wait on one (D-148)."""
    watching = Watching(deployed=True)
    flow = watching.run_to_watch_and_report()
    flow.release_parts = Reader(raises)
    assert flow.step().kind is StepKind.RAN
    assert flow.release_parts.asked == []
    assert flow.step().kind is StepKind.REPLIED
    kept = list(flow.record.kept)
    step = flow.step()
    assert (step.kind, step.reason) == (
        StepKind.REFUSED,
        "the footprint Release part couldn't be read: OSError",
    )
    assert flow.record.kept == kept
    assert len(watching.github.placed) == 1
    assert watching.reads_asked() == []
