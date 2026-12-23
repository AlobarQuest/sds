"""Rule 35: a member's app that's down is told to the Warden while the Warden's stop is set, or
can't be read, and nothing is restarted or started until it's lifted."""

import pytest

from sds.orchestrator.stop import Switch

HOLDS = pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])


@HOLDS
def test_rule_35_under_the_stop_a_down_app_is_told_once_and_nothing_is_started(
    down_app, hub, stop, switch
):
    stop.switch = switch

    for _ in range(3):
        down_app.look()

    [outage] = hub.outages()
    assert "Warden's stop" in outage["message"]
    flow = down_app.flow
    assert (flow.works(), flow.member_record.kept, flow.restarts.asked) == ((), [], [])


@HOLDS
def test_rule_35_an_app_thats_back_under_the_stop_resolves_its_alert(down_app, hub, stop, switch):
    stop.switch = switch
    down_app.look()
    [outage] = hub.outages()

    down_app.look(up=True)

    assert outage["key"] not in hub.open
    assert hub.took == ["firing", "resolved"]


@HOLDS
def test_rule_35_an_app_still_down_once_the_stop_is_lifted_is_restarted_and_not_told_again(
    down_app, hub, stop, switch
):
    stop.switch = switch
    down_app.look()
    stop.switch = Switch.CLEAR

    down_app.look()
    down_app.restarts_it()

    assert len(down_app.flow.restarts.restarted) == 1
    assert len(hub.outages()) == 1
