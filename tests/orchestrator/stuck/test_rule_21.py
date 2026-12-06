"""Rule 21, for stuck work: it stays past Release's time limit, as stopped work does, and a step run
again does no harm."""

from datetime import timedelta

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved
from sds.orchestrator.stages import Stage


def test_rule_21_it_is_past_releases_time_limit(flow, stuck):
    stuck()
    arrived = flow.of(Moved)[-1].at
    limit = flow.limits.of(Stage.RELEASE)
    assert flow.orchestrator.past_limit(flow.work, arrived + limit) is None
    past = flow.orchestrator.past_limit(flow.work, arrived + limit + timedelta(seconds=1))
    assert past is not None
    assert (past.stage, past.since, past.limit) == (Stage.RELEASE, arrived, limit)


def test_rule_21_its_step_is_an_alert_and_running_it_again_is_the_same(flow, stuck):
    stuck()
    kept = list(flow.record.kept)
    first, second = flow.step(), flow.step()
    assert first == second
    assert first.kind is StepKind.STUCK
    assert first.alert
    assert flow.record.kept == kept
