"""A runner over Make for a dependency update, whose install takes a set time, and whose stations
hold back each later ask of it for the pause, as the wiring makes them."""

from dataclasses import replace

import pytest

from sds.instance.alarm import Alarm
from sds.instance.alert_keys import WorkAlerts
from sds.instance.runner import Runner
from tests.instance.conftest import HELD_EVERY
from tests.make.stage.conftest import INSTALL, making
from tests.make.stage.step_ask_pause.conftest import paused

__all__ = ["making", "paused"]


@pytest.fixture
def installing(wired, paused):
    """Builds the work just before its install, which takes `seconds`. Gives back its flow, its
    script, and the runner."""

    def build(seconds):
        flow, steps, _ = paused(INSTALL, seconds)
        orchestrator = flow.orchestrator
        parts = replace(
            wired,
            orchestrator=orchestrator,
            alarm=Alarm(orchestrator, wired.sender, WorkAlerts("instance-1"), HELD_EVERY),
            reporters=(),
            works=flow.record,
            stop=flow.stop,
        )
        return flow, steps, Runner(parts, lambda: flow.now)

    return build
