"""Rule 35, for the record's backup: under the Warden's stop nothing is asked and no missed night is
raised, and a night missed meanwhile is asked for as soon as the stop clears."""

import pytest

from sds.instance.runner_alerts import RunnerAlert
from sds.orchestrator.stop import Switch
from tests.instance.run.record_backup.conftest import A_DAY, NIGHT


@pytest.mark.parametrize("held", [Switch.STOPPED, Switch.UNREADABLE])
def test_rule_35_under_the_stop_nothing_is_asked_or_raised_and_once_clear_its_asked_at_once(
    a_pass, clock, stop, backups, titles, nights, held
):
    stop.switch = held
    a_pass()
    clock.now += 3 * A_DAY
    a_pass()
    assert backups.asked == []
    assert titles(RunnerAlert.RECORD_BACKUP_MISSED) == 0

    stop.switch = Switch.CLEAR
    a_pass()
    assert nights() == [NIGHT + 3 * A_DAY]


def test_rule_35_a_stop_set_as_the_run_starts_holds_the_ask_and_costs_no_wait(
    a_lane, clock, stop, backups
):
    lane = a_lane()
    stop.switch = Switch.STOPPED
    assert lane.report(clock()) == ()
    assert backups.asked == []

    stop.switch = Switch.CLEAR
    lane.report(clock())
    assert len(backups.asked) == 1


def test_rule_35_an_ask_already_sent_when_the_stop_is_set_is_still_entered(
    a_lane, clock, stop, backups, nights
):
    def then_stopped(resource, ask_id):
        stop.switch = Switch.STOPPED
        return backups.back_up(resource, ask_id)

    a_lane(back_up=then_stopped).report(clock())
    assert nights() == [NIGHT]
