"""The record's nightly backup: a due night is asked for once and entered, by the landlord's name
for the record, and a failure is asked for again the same night."""

from sds.identity_and_secrets.landlord_backup import couldnt_back_up
from sds.instance.record_backup_lane import Night, record_resource
from sds.instance.runner_alerts import RunnerAlert
from sds.intake.backup_lane import CHECK_EVERY
from sds.orchestrator.entries import Moved
from tests.instance.run.record_backup.conftest import A_DAY, AN_HOUR, CLIENT, NIGHT


def came_to(reports):
    return [report.night for report in reports]


def test_a_due_night_is_asked_for_once_by_the_records_name_and_entered(
    a_lane, clock, backups, nights
):
    lane = a_lane()
    assert came_to(lane.report(clock())) == [Night.GOOD]
    clock.later(AN_HOUR)
    assert came_to(lane.report(clock())) == [Night.GOOD]

    [(resource, _)] = backups.asked
    assert resource == record_resource(CLIENT) == "client-a-record"
    assert nights() == [NIGHT]


def test_the_next_night_is_asked_for_when_its_due_and_not_before(a_lane, clock, backups, nights):
    lane = a_lane()
    lane.report(clock())
    clock.now = NIGHT + A_DAY - CHECK_EVERY / 60
    lane.report(clock())
    assert len(backups.asked) == 1

    clock.now = NIGHT + A_DAY
    lane.report(clock())
    first, second = backups.asked
    assert first != second
    assert nights() == [NIGHT, NIGHT + A_DAY]


def test_a_failure_isnt_asked_again_in_the_next_pass_and_is_an_hour_later(a_lane, clock, backups):
    backups.unsure = 1
    lane = a_lane()
    assert Night.COULDNT_CHECK in came_to(lane.report(clock()))
    clock.later(60)
    assert lane.report(clock()) == ()

    clock.later(AN_HOUR)
    assert came_to(lane.report(clock())) == [Night.GOOD]
    first, again = backups.asked
    assert first == again


def test_a_long_ask_that_fails_is_made_again_an_hour_after_it_ended(a_lane, clock):
    asked = []

    def slow(resource, ask_id):
        asked.append(ask_id)
        clock.later(2 * AN_HOUR)
        return couldnt_back_up("made-up")

    lane = a_lane(back_up=slow)
    lane.report(clock())
    clock.later(AN_HOUR - 1)
    assert lane.report(clock()) == ()
    clock.later(1)
    lane.report(clock())
    assert len(asked) == 2


def test_a_refusal_is_a_report_refused_that_says_which(a_pass, backups, hub, titles):
    backups.refuse = True
    a_pass()
    assert titles(RunnerAlert.REPORT_REFUSED) == 1
    assert any("too_large" in alert["message"] for alert in hub.sent)


def test_the_entry_never_moves_through_the_flow(a_pass, clock, record, nights):
    a_pass()
    clock.later(AN_HOUR)
    a_pass()
    assert nights() == [NIGHT]
    assert [entry for entry in record.kept if type(entry) is Moved] == []
