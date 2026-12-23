"""Rule 6 on the conveyor: work stuck after its failed health check gets a `Stuck` entry at Watch
and report, by the instance, naming the reply that holds why; it stands stuck there, with no line,
and no move, and a step run again adds nothing (rule 21). The Warden's close of it is Watch
and report's account (D-151, D-158, D-162): what the app runs, whether the revert was written and
the default branch moved to it, and each branch deleted or left."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Closed, Held, Moved, Outcome, Stuck
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from tests.orchestrator.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    HEAD,
    WAYS,
    account,
    close,
    deleted,
    left,
    lift,
    stuck_again,
    stuck_on_the,
    wardens_retry,
)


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
    assert len(flow.of(Held)) == (way in AFTER_THE_HOLD)
    assert flow.of(Moved)[-1].stage is Stage.WATCH_AND_REPORT


@pytest.mark.parametrize("way", WAYS)
def test_rule_6_the_wardens_close_of_stuck_work_is_watch_and_reports_account(way):
    """D-158, D-162: the close says where the rollback stood, naming the revert it wrote, and each
    round branch; the stage then adds its own line once, and the work ends."""
    watching, _ = stuck_on_the(way)
    flow = watching.flow

    assert close(watching) == STORED

    [closed] = flow.of(Closed)
    assert closed.stage is Stage.WATCH_AND_REPORT
    assert closed.account == account(flow, way, deleted(flow))
    if way in AFTER_THE_HOLD:
        lift(watching)
    assert watching.run().kind is StepKind.FINISHED
    [line] = watching.lines()
    assert line.outcome is Outcome.DONE
    place = where_it_stands(flow.work, flow.record.kept)
    assert place is not None
    assert place.finished


@pytest.mark.parametrize("way", WAYS)
def test_rule_6_the_close_names_a_round_branch_watch_and_report_left(way):
    watching, _ = stuck_on_the(way, branch_left=True)

    assert close(watching) == STORED

    [closed] = watching.flow.of(Closed)
    assert closed.account == account(watching.flow, way, left(watching.flow))
    assert HEAD not in (closed.account or "")


@pytest.mark.parametrize(
    ("first", "then"),
    [
        ("another commit", "deploy"),
        ("deploy", "another commit"),
        ("health", "checks"),
        ("revert", "revert"),
        ("checks", "put"),
        ("put", "put"),
    ],
)
def test_rule_6_after_a_retry_the_close_reads_the_renamed_call_it_is_stuck_on(first, then):
    """Stuck again after the Warden's retry, on a call under its new name."""
    watching, _ = stuck_on_the(first)
    assert wardens_retry(watching) == STORED
    stuck_again(watching, then)

    assert close(watching) == STORED

    [closed] = watching.flow.of(Closed)
    assert closed.account == account(watching.flow, then, deleted(watching.flow))
