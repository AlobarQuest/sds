"""Rule 11, for house rule 4's restarts: the limit on restarts bounds what SDS does alone. A
Warden's retry of a restart past that limit asks once more, and the record names the Warden as who
acted."""

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Called, Replied, Retried
from sds.orchestrator.stages import Stage


def test_rule_11_the_wardens_retry_past_the_restart_limit_asks_once_more_named_as_the_wardens(
    flow,
):
    flow.lane = flow.a_lane(attempts=1)
    flow.restarts.unsure = 3
    flow.report()
    with pytest.raises(StageRaisedError):
        flow.run()
    asked = len(flow.restarts.asked)
    last = [entry for entry in flow.of(Replied) if entry.stage is Stage.RELEASE][-1]
    flow.record.add(
        Retried(
            work=flow.work,
            stage=Stage.RELEASE,
            round=1,
            by=flow.warden,
            at=flow.now,
            call_name=last.call_name,
        )
    )

    assert flow.run().kind is StepKind.FINISHED

    assert len(flow.restarts.asked) == asked + 1
    kept = flow.record.kept
    [retried] = [entry for entry in kept if type(entry) is Retried]
    assert retried.by.kind is ActorKind.WARDEN
    after = kept[kept.index(retried) + 1 :]
    first_ask = next(entry for entry in after if type(entry) is Called)
    assert first_ask.stage is Stage.RELEASE
