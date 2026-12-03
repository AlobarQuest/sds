"""Rule 21, the conveyor's part, for work that came to the Warden: it waits under Propose's time
limit, and a step run again does no harm."""

from datetime import timedelta

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage


def test_rule_21_it_stays_under_proposes_time_limit(flow, came):
    came()
    limit = flow.limits.of(Stage.PROPOSE)
    arrived = flow.now
    assert flow.orchestrator.past_limit(flow.work, arrived + limit) is None
    past = flow.orchestrator.past_limit(flow.work, arrived + limit + timedelta(seconds=1))
    assert past is not None
    assert (past.stage, past.since, past.limit) == (Stage.PROPOSE, arrived, limit)


def test_rule_21_its_step_is_an_alert_and_running_it_again_is_the_same(flow, came):
    came()
    kept = list(flow.record.kept)
    first, second = flow.step(), flow.step()
    assert first == second
    assert first.kind is StepKind.CAME_TO_THE_WARDEN
    assert first.alert
    assert flow.record.kept == kept
