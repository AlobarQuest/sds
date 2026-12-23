"""Rule 21, for the record's backup: a night asked for again does no harm, a missed one is raised
until a backup is stored, whatever restarts, and the long ask holds back nothing else."""

import threading

import pytest

from sds.identity_and_secrets.landlord_backup import BACKUP_TIMEOUT
from sds.instance.record_backup_lane import TIME_LIMIT, Night, RecordBackupReport
from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from tests.instance.run.conftest import let_the_work_off_the_loop_finish, unwrapped
from tests.instance.run.record_backup.conftest import A_DAY, AN_HOUR, GRACE, NIGHT

ALWAYS = 1000
MISSED = RunnerAlert.RECORD_BACKUP_MISSED


def missed(reports):
    return [report for report in reports if report.night is Night.MISSED]


def test_rule_21_a_night_that_was_entered_isnt_asked_again_after_a_restart(a_lane, clock, backups):
    a_lane().report(clock())
    assert a_lane().report(clock()) == (RecordBackupReport(Night.GOOD),)
    assert len(backups.asked) == 1


def test_rule_21_a_night_whose_entry_was_lost_is_asked_again_with_the_same_ask_id(
    a_lane, clock, backups, record, nights, monkeypatch
):
    def raises(entry):
        raise OSError("made-up")

    with monkeypatch.context() as lost:
        lost.setattr(record, "add", raises)
        [unsure, _] = a_lane().report(clock())
    assert unsure.night is Night.COULDNT_CHECK

    a_lane().report(clock())
    first, again = backups.asked
    assert first == again
    assert len(backups.dumped) == 1
    assert nights() == [NIGHT]


def test_rule_21_a_missed_night_counts_from_the_last_good_one_in_the_record(a_lane, clock, backups):
    a_lane().report(clock())
    backups.unsure = ALWAYS
    clock.now = NIGHT + A_DAY + GRACE
    assert missed(a_lane().report(clock())) == []

    clock.later(1)
    # Two runners that have just started find the same.
    for lane in (a_lane(), a_lane()):
        assert missed(lane.report(clock())) == [RecordBackupReport(Night.MISSED, last_good=NIGHT)]


def test_rule_21_a_failed_ask_with_never_a_good_night_is_a_missed_night(a_lane, clock, backups):
    backups.unsure = ALWAYS
    clock.now = NIGHT
    assert missed(a_lane().report(clock())) == [RecordBackupReport(Night.MISSED)]


def test_rule_21_a_missed_night_is_raised_once_and_closed_by_a_backup(
    a_pass, clock, backups, titles, hub
):
    backups.unsure = 2
    for _ in range(2):
        a_pass()
        clock.later(AN_HOUR)
    assert titles(MISSED) == 1
    [alert] = [sent for sent in hub.sent if sent["title"] == MISSED.title]
    assert alert["severity"] == "critical"

    a_pass()
    backups.unsure = ALWAYS
    clock.later(3 * 24 * AN_HOUR)
    a_pass()
    assert titles(MISSED) == 2


def test_rule_21_a_record_that_cant_be_read_is_couldnt_check_and_closes_nothing(
    a_pass, clock, backups, record, titles, monkeypatch
):
    def raises(work):
        raise OSError("zz-database-said")

    backups.unsure = ALWAYS
    a_pass()
    clock.later(AN_HOUR)
    asked = len(backups.asked)
    with monkeypatch.context() as unread:
        unread.setattr(record, "entries", raises)
        a_pass()
    assert len(backups.asked) == asked

    clock.later(AN_HOUR)
    a_pass()
    assert (titles(MISSED), titles(RunnerAlert.REPORT_COULDNT_CHECK)) == (1, 1)


def test_rule_21_an_unread_record_never_says_no_night_was_missed(a_lane, clock, record):
    record.entries = lambda work: 1 / 0
    [report] = a_lane().report(clock())
    assert report.night is Night.UNREAD
    assert "ZeroDivisionError" in report.reason


def test_rule_21_the_lane_has_its_own_limit_and_the_others_keep_theirs(wired, alone):
    limits = {each.name: vars(each.reporter.reporter)["_limit"] for each in alone.reporters}
    assert list(limits.values()) == [TIME_LIMIT]
    assert TIME_LIMIT > BACKUP_TIMEOUT
    others = [each for each in wired.reporters if each.name not in limits]
    timed = [getattr(each.reporter, "reporter", each.reporter) for each in others]
    assert {vars(each)["_limit"] for each in timed} == {1800}


@pytest.fixture
def held_ask(alone, backups):
    """The ask, held until the test's end. Gives an event that's set once it's under way."""
    entered, gate = threading.Event(), threading.Event()

    def held(resource, ask_id):
        entered.set()
        assert gate.wait(20)
        return backups.back_up(resource, ask_id)

    [lane] = alone.reporters
    unwrapped(lane).back_up = held
    yield entered
    gate.set()
    let_the_work_off_the_loop_finish()


def test_rule_21_a_runner_asked_to_end_doesnt_wait_for_the_ask(alone, clock, held_ask, monkeypatch):
    monkeypatch.setattr(alone.background, "_grace", 0)
    runner = Runner(alone, clock)
    runner.one_pass()
    assert held_ask.wait(20)

    ending = threading.Thread(target=runner.finish, daemon=True)
    ending.start()
    ending.join(10)
    assert not ending.is_alive()
