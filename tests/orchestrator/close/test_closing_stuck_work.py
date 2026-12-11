"""The Warden's close of work that SDS raised as stuck at Release (D-109, D-127).

The stuck work is `tests/orchestrator/stuck/conftest.py`'s, taken as it is.
"""

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.closing import CantClose
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Moved
from sds.orchestrator.stages import Stage
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.stuck.conftest import stuck

__all__ = ["stuck"]


def cant_close(answer, why):
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_CLOSE
    assert answer.reason == f"{Refusal.CANT_CLOSE.value}: {why.value}"


def test_stuck_work_is_closed_by_the_warden_at_release_in_its_round(flow, stuck, close):
    raised = stuck()
    assert close() == STORED
    [entry] = flow.of(Closed)
    assert (entry.stage, entry.round, entry.by) == (Stage.RELEASE, raised.round, WHO_CLOSED)


def test_the_conveyor_moves_closed_stuck_work_to_watch_and_report_with_no_line_at_release(
    flow, stuck, close
):
    """D-148: Release keeps only its close, and Watch and report runs."""
    stuck()
    lines = flow.lines()
    close()
    before = list(flow.record.kept)
    step = flow.step()
    assert step.kind is StepKind.MOVED
    assert step.alert is False
    assert flow.record.kept[: len(before)] == before
    assert [type(entry) for entry in flow.record.kept[len(before) :]] == [Moved]
    assert flow.lines() == lines
    assert flow.run().kind is StepKind.FINISHED


def test_closed_stuck_work_is_never_past_its_limit(flow, stuck, close):
    stuck()
    close()
    later = flow.now + flow.limits.of(Stage.RELEASE) * 2
    assert flow.orchestrator.past_limit(flow.work, later) is None


def test_a_second_close_of_stuck_work_is_refused_as_already_closed(flow, stuck, close):
    stuck()
    close()
    cant_close(close(), CantClose.CLOSED)
    assert len(flow.of(Closed)) == 1


def test_work_at_release_that_isnt_stuck_is_refused_as_not_come_to_the_warden(flow, close):
    flow.run_to(Stage.RELEASE)
    cant_close(close(), CantClose.DIDNT_COME_TO_THE_WARDEN)
    assert flow.of(Closed) == []
