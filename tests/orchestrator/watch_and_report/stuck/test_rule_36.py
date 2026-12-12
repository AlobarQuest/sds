"""Rule 36 on the conveyor: work stuck after its failed health check isn't rolled back, so nothing
is held while it's stuck, nor once the Warden's close has ended it."""

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held
from tests.orchestrator.watch_and_report.stuck.conftest import WAYS, close, stuck_on_the


@pytest.mark.parametrize("way", WAYS)
def test_rule_36_nothing_is_held_while_stuck_or_after_the_close(way):
    watching, _ = stuck_on_the(way)
    flow = watching.flow
    assert flow.step().kind is StepKind.STUCK
    assert flow.of(Held) == []

    assert close(watching) == STORED
    assert watching.run().kind is StepKind.FINISHED

    assert flow.of(Held) == []
