"""Each separate time a member's app goes down notifies the Warden, however it came back between,
and one outage notifies once."""

import pytest

from tests.members_and_directives.restart.conftest import COULDNT

FIRING, RESOLVED = "firing", "resolved"


@pytest.mark.parametrize("off", [False, True], ids=["house rule 4 on", "house rule 4 off"])
def test_an_app_back_without_a_restart_and_down_again_notifies_twice(down_app, hub, off):
    down_app.off = off
    down_app.start()

    down_app.look()
    down_app.look(up=True)
    assert hub.open == set()
    down_app.look()

    assert len(hub.outages()) == 2
    assert down_app.flow.restarts.asked == []


@pytest.mark.parametrize("restarted_after", ["the outage", "the app is back"])
def test_the_instance_restarted_between_two_outages_notifies_twice(down_app, hub, restarted_after):
    down_app.look()
    if restarted_after == "the outage":
        down_app.start()
    down_app.look(up=True)
    if restarted_after == "the app is back":
        down_app.start()
    down_app.look()

    assert len(hub.outages()) == 2


def test_an_app_a_restart_brought_back_that_is_down_at_the_next_look_notifies_twice(down_app, hub):
    down_app.look()
    down_app.restarts_it()
    down_app.look()
    down_app.look()

    assert len(hub.outages()) == 2


def test_an_app_still_down_over_several_runs_notifies_once(down_app, hub):
    for _ in range(100):
        down_app.look()

    assert len(hub.outages()) == 1
    assert RESOLVED not in hub.took


def test_couldnt_check_between_two_failures_resolves_nothing(down_app, hub):
    down_app.look()
    down_app.look(*[COULDNT] * 3)
    down_app.look()

    assert len(hub.outages()) == 1
    assert RESOLVED not in hub.took


def test_an_app_that_stays_up_is_resolved_once_after_each_start(down_app, hub):
    for _ in range(3):
        down_app.look(up=True)
    assert hub.took == [RESOLVED]

    down_app.start()
    down_app.look(up=True)

    assert hub.took == [RESOLVED, RESOLVED]
    assert hub.outages() == []


def test_a_resolve_that_couldnt_be_sent_is_sent_on_the_next_run(down_app, hub):
    down_app.look()
    hub.unreachable = True
    down_app.look(up=True)
    hub.unreachable = False
    assert hub.took == [FIRING]

    down_app.look(up=True)

    assert hub.took == [FIRING, RESOLVED]
    assert hub.open == set()


def test_an_app_down_again_before_its_resolve_was_sent_notifies_twice(down_app, hub):
    down_app.look()
    hub.unreachable = True
    down_app.look(up=True)
    down_app.look()
    down_app.look()
    hub.unreachable = False

    down_app.look()

    assert hub.took == [FIRING, RESOLVED, FIRING]
    assert len(hub.outages()) == 2


def test_an_outage_that_ended_before_its_alert_was_sent_is_still_told_then_resolved(down_app, hub):
    hub.unreachable = True
    down_app.look()
    down_app.look(up=True)
    hub.unreachable = False

    down_app.look(up=True)

    assert hub.took == [FIRING, RESOLVED]
    assert len(hub.outages()) == 1


def test_two_outages_that_ended_before_their_alerts_were_sent_are_each_told_once(down_app, hub):
    hub.unreachable = True
    for up in (False, True, False, True):
        down_app.look(up=up)
    hub.unreachable = False

    down_app.look(up=True)

    assert hub.took == [FIRING, RESOLVED, FIRING, RESOLVED]
    assert len(hub.outages()) == 2
