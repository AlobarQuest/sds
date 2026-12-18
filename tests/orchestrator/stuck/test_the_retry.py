"""The Warden's retry of stuck work (HQ decision D-127): the entry, and where the work stands after
it. Release on the conveyor after a retry is in `tests/release/retried/`."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Retried, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.stuck.conftest import add_refusal, retried_entry, stuck_entry


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


@pytest.mark.parametrize(
    "stage",
    [
        stage
        for stage in Stage
        if stage not in (Stage.MAKE, Stage.VERIFY, Stage.RELEASE, Stage.WATCH_AND_REPORT)
    ],
)
def test_it_is_refused_at_any_stage_but_make_verify_release_or_watch_and_report(flow, stage):
    with pytest.raises(
        ValueError, match="^the Warden retries only at Make, Verify, Release, or Watch and report$"
    ):
        retried_entry(flow, stage=stage)


@pytest.mark.parametrize("call_name", ["", "  ", None, 1])
def test_it_is_refused_without_a_call_name(flow, call_name):
    with pytest.raises(
        ValueError,
        match="^a retry names the call of the stuck entry or the reply it retries$",
    ):
        retried_entry(flow, call_name)


def test_its_key_is_the_work_where_it_stands_and_the_call_name(flow):
    entry = retried_entry(flow)
    assert (entry.key.kind, entry.key.stage, entry.key.round, entry.key.name) == (
        Retried.__name__,
        Stage.RELEASE,
        1,
        "merge",
    )


def test_retried_work_isnt_stuck(flow, stuck):
    stuck()
    flow.record.add(retried_entry(flow))
    assert place_of(flow).stuck is None


def test_retried_work_runs_release_again_in_the_same_round(flow, stuck):
    stuck()
    flow.record.add(retried_entry(flow))
    assert flow.step().kind is not StepKind.STUCK
    assert len(flow.stages[Stage.RELEASE].given) == 1
    assert flow.visits()[-1] == (Stage.RELEASE, 1)


def test_a_later_stuck_entry_in_the_round_makes_it_stuck_again(flow, stuck):
    stuck()
    flow.record.add(retried_entry(flow))
    add_refusal(flow, "merge again")
    later = stuck_entry(flow, "merge again")
    flow.record.add(later)
    assert place_of(flow).stuck == later
    assert flow.step().kind is StepKind.STUCK


def test_a_retry_answers_only_the_stuck_entry_it_names(flow, stuck):
    first = stuck()
    add_refusal(flow, "merge again")
    later = stuck_entry(flow, "merge again")
    flow.record.add(later)
    flow.record.add(retried_entry(flow, first.call_name))
    assert place_of(flow).stuck == later


def test_a_repeat_of_the_retry_adds_nothing(flow, stuck):
    stuck()
    entry = retried_entry(flow)
    flow.record.add(entry)
    kept = list(flow.record.kept)
    flow.record.add(entry)
    assert flow.record.kept == kept


def stopped(flow):
    return Stopped(
        work=flow.work, stage=Stage.RELEASE, round=1, by=flow.instance, at=flow.now, reason="a stop"
    )


def test_a_retry_after_a_stop_leaves_the_work_stuck(flow, stuck):
    """The retry stays in the record and changes nothing, as a close after a stop does."""
    raised = stuck()
    flow.record.add(stopped(flow))
    flow.record.add(retried_entry(flow))
    assert place_of(flow).stuck == raised


def test_a_retry_before_a_stop_still_answers_the_stuck_entry(flow, stuck):
    stuck()
    flow.record.add(retried_entry(flow))
    flow.record.add(stopped(flow))
    assert place_of(flow).stuck is None
