"""Rule 35, for Change Manager's credential: a stop set while the lane checks holds the place, and a
held run isn't a failure."""

import pytest

from sds.instance.runner_alerts import RunnerAlert
from sds.instance.runner_health import LaneState
from sds.orchestrator.stop import Switch
from tests.instance.run.alerts.conftest import titled


@pytest.mark.parametrize("when", ["before the run", "during the check"])
def test_rule_35_a_stop_holds_the_place_and_isnt_a_failure(
    joined, run, stop, landlord, change_manager, hub, when
):
    wired = joined()
    [name] = [lane.name for lane in wired.reporters]
    once = run(wired)
    if when == "before the run":
        stop.switch = Switch.STOPPED
    else:
        change_manager.asked = lambda: setattr(stop, "switch", Switch.STOPPED)

    once()

    assert landlord.places == []
    assert wired.health.look().lanes[name] is LaneState.HELD
    assert titled(hub, RunnerAlert.CREDENTIAL_NOT_KNOWN_TO_WORK.title) == []

    change_manager.asked = lambda: None
    stop.switch = Switch.CLEAR
    once()
    assert len(landlord.places) == 1
    assert wired.health.look().lanes[name] is LaneState.IN_TIME
