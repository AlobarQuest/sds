"""Rule 35: under the Warden's stop the restart lane starts nothing, whatever is down, and it
goes on once the stop is lifted."""

from datetime import timedelta

import pytest

from sds.intake.restart_lane import Then
from sds.orchestrator.stop import Switch


@pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_the_stop_holds_every_restart_until_its_lifted(flow, switch):
    flow.stop.switch = switch

    assert flow.report() == ()
    assert flow.works() == ()

    flow.stop.switch = Switch.CLEAR
    flow.now += timedelta(minutes=5)
    flow.report()
    assert [down.then for down in flow.downs] == [Then.RESTARTED]
    assert len(flow.works()) == 1
