"""Rule 36 on the conveyor: work stuck before its app is back isn't rolled back, so nothing is held,
nor once the Warden's close has ended it. Work stuck once the app is back stays held, stuck or
closed, until the Warden lifts the hold."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held
from tests.orchestrator.watch_and_report.stuck.conftest import (
    AFTER_THE_HOLD,
    BEFORE_THE_HOLD,
    close,
    lift,
    stuck_on_the,
)


@pytest.mark.parametrize("way", BEFORE_THE_HOLD)
def test_rule_36_nothing_is_held_while_the_app_isnt_back_or_after_the_close(way):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    assert flow.step().kind is StepKind.STUCK
    assert flow.of(Held) == []

    assert close(watching) == STORED
    assert watching.run().kind is StepKind.FINISHED

    assert flow.of(Held) == []


@pytest.mark.parametrize("way", AFTER_THE_HOLD)
def test_rule_36_work_stuck_with_its_app_back_stays_held_until_the_lift(way):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    [hold] = flow.of(Held)
    assert flow.step().kind is StepKind.STUCK

    assert close(watching) == STORED

    assert watching.run().kind is StepKind.CHANGE_HELD
    assert flow.of(Held) == [hold]
    lift(watching)
    assert watching.run().kind is StepKind.FINISHED
