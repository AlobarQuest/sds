"""House rule 4 switched off and on again while the member's app is down, by the real runner: the
app is restarted on the lane's next run, and the open alert no longer says that the rule is off."""

import pytest

from sds.intake.restart_lane import Then
from tests.members_and_directives.changes_in_force.conftest import switch
from tests.members_and_directives.restart.conftest import NAME


def switches(down_app, number, on):
    down_app.flow.member_record.add(switch(4, number, on=on, member=NAME))


def last_said(hub):
    return hub.outages()[-1]["message"]


@pytest.mark.parametrize("restarted", [False, True], ids=["the same process", "a new process"])
def test_an_app_down_is_restarted_and_its_alert_stops_saying_the_rule_is_off(
    down_app, hub, restarted
):
    switches(down_app, 1, on=False)
    down_app.look()
    assert Then.TURNED_OFF.value in last_said(hub)
    assert down_app.flow.works() == ()

    switches(down_app, 2, on=True)
    if restarted:
        down_app.start()
    down_app.look()

    assert Then.RESTARTED.value in last_said(hub)
    assert hub.took == ["firing", "resolved", "firing"]
    assert len(hub.open) == 1
    down_app.restarts_it()
    down_app.look(up=True)
    assert hub.open == set()


def test_an_app_that_stays_down_after_the_switch_is_told_once_more_and_no_oftener(down_app, hub):
    switches(down_app, 1, on=False)
    down_app.look()
    switches(down_app, 2, on=True)
    for _ in range(10):
        down_app.look()

    assert len(hub.outages()) == 2


def test_the_rule_switched_off_twice_over_one_outage_is_told_each_time_its_on_again(down_app, hub):
    for number in (1, 3):
        switches(down_app, number, on=False)
        down_app.look()
        switches(down_app, number + 1, on=True)
        down_app.look()
        assert Then.TURNED_OFF.value not in last_said(hub)


def test_an_app_that_went_down_after_the_switch_is_told_once(down_app, hub):
    down_app.look(up=True)
    switches(down_app, 1, on=False)
    switches(down_app, 2, on=True)
    down_app.look()
    down_app.look()

    assert len(hub.outages()) == 1
    assert hub.took == ["resolved", "firing"]


@pytest.mark.parametrize("restarted", [False, True], ids=["the same process", "a new process"])
def test_an_app_down_again_after_a_restart_is_told_once_for_each_switch(down_app, hub, restarted):
    """A restart brought the app back between two runs, so the rule off is first said by the alert
    of the next time it's down."""
    down_app.look()
    down_app.restarts_it()
    down_app.flow.app.up = False
    switches(down_app, 1, on=False)
    if restarted:
        down_app.start()
    down_app.look()
    assert Then.TURNED_OFF.value in last_said(hub)
    told = len(hub.outages())

    switches(down_app, 2, on=True)
    for _ in range(3):
        down_app.look()

    assert Then.TURNED_OFF.value not in last_said(hub)
    assert len(hub.outages()) == told + 1


def test_alert_hub_unreachable_at_the_switch_is_told_once_it_answers(down_app, hub):
    """The old alert's end and the new alert wait, in that order, until alert-hub takes them."""
    switches(down_app, 1, on=False)
    down_app.look()
    switches(down_app, 2, on=True)
    hub.unreachable = True
    for _ in range(2):
        down_app.look()
    assert hub.took == ["firing"]

    hub.unreachable = False
    down_app.look()
    assert hub.took == ["firing", "resolved", "firing"]
    assert Then.TURNED_OFF.value not in last_said(hub)
