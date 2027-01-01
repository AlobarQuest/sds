"""Rule 35: under the Warden's stop the restart lane still tells of an app that's down or back, and
it restarts nothing, starts no work, and adds nothing to the record. It goes on once the stop is
lifted."""

import pytest

from sds.intake.restart_lane import AppBack, AppDown, Then
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.stop import Switch
from tests.members_and_directives.restart.conftest import (
    APP,
    CLIENT,
    MEMBER,
    NAME,
    SECOND,
    SECONDS_APP,
    SECONDS_NAME,
)

HOLDS = pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])


@HOLDS
def test_rule_35_the_stop_holds_every_restart_until_its_lifted(flow, switch):
    flow.stop.switch = switch

    assert flow.report() == ()
    assert flow.downs == [AppDown(NAME, APP, Then.STOPPED)]
    assert (flow.works(), flow.member_record.kept) == ((), [])

    flow.stop.switch = Switch.CLEAR
    flow.later(minutes=5)
    flow.report()
    assert [down.then for down in flow.downs] == [Then.RESTARTED]
    assert len(flow.works()) == 1


@HOLDS
def test_rule_35_an_app_thats_back_under_the_stop_is_told(flow, switch):
    flow.stop.switch = switch
    flow.report()
    flow.app.up = True
    flow.later(minutes=5)

    assert flow.report() == ()
    assert (flow.downs, flow.backs) == ([], [AppBack(NAME, APP)])


@HOLDS
def test_rule_35_a_stop_set_while_the_lane_looks_holds_the_restart(flow, switch):
    """The stop is asked after the last read before a restart, not only as the run starts."""
    works = flow.record.works

    def set_as_the_works_are_read():
        flow.stop.switch = switch
        return works()

    flow.record.works = set_as_the_works_are_read

    assert flow.report() == ()
    assert [down.then for down in flow.downs] == [Then.STOPPED]
    assert (works(), flow.member_record.kept) == ((), [])


@HOLDS
def test_rule_35_a_stop_set_partway_through_the_members_holds_the_next_members_restart(
    flow, switch
):
    """The stop is set as the first member's restart starts."""
    flow.lane = flow.a_lane(members=lambda: Portfolio(CLIENT, [MEMBER, SECOND]))
    add = flow.record.add

    def set_as_a_restart_starts(entry):
        add(entry)
        flow.stop.switch = switch

    flow.record.add = set_as_a_restart_starts

    [started] = flow.report()
    assert started.member == NAME
    assert flow.downs == [
        AppDown(NAME, APP, Then.RESTARTED),
        AppDown(SECONDS_NAME, SECONDS_APP, Then.STOPPED),
    ]
    assert len(flow.works()) == 1
