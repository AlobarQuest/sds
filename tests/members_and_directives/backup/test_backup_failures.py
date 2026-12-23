"""House rule 5's failure paths: a refused backup is stuck at Release with the refusal in the
record; a backup asked again dumps each database once, the Warden's retry too; couldn't check after
every try waits at Release, where its time limit raises it; a lane run again starts no second
backup while one is open, or once one started for the due time; and a member with no database gets
a line in its record and no work."""

import pytest

from sds.identity_and_secrets import backup_call
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.intake.answers import Taken
from sds.intake.backup_lane import CHECK_EVERY, NO_DATABASE, BackupMissed
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import Replied, Retried, Stuck
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.record.member_entries import Reported
from sds.release.calls import CouldntCheckError
from tests.members_and_directives.backup.conftest import DATABASES, NAME


def _release_replies(flow):
    return [entry for entry in flow.of(Replied) if entry.stage is Stage.RELEASE]


def test_a_refused_backup_is_stuck_at_release_with_the_refusal(flow):
    flow.backups.refuse = True
    flow.report()

    assert flow.run().kind is StepKind.STUCK

    [stuck] = flow.of(Stuck)
    assert stuck.stage is Stage.RELEASE
    [replied] = _release_replies(flow)
    assert replied.call_name == stuck.call_name
    database = DATABASES[0]
    read = backup_call.read_reply(
        replied.reply.data, database, backup_call.ask_id_of(flow.work_name(), database)
    )
    assert read.refusal is Refusal.TOO_LARGE
    assert flow.backups.asked == [(database, backup_call.ask_id_of(flow.work_name(), database))]


def test_a_backup_asked_again_after_couldnt_check_dumps_each_database_once(flow):
    flow.backups.unsure = 1
    flow.report()

    assert flow.run().kind is StepKind.FINISHED

    first, second, third = flow.backups.asked
    assert first == second == (DATABASES[0], backup_call.ask_id_of(flow.work_name(), DATABASES[0]))
    assert third == (DATABASES[1], backup_call.ask_id_of(flow.work_name(), DATABASES[1]))
    assert len(flow.backups.dumped) == 2


def test_couldnt_check_after_every_try_waits_at_release(flow):
    flow.backups.unsure = 3
    flow.report()

    with pytest.raises(StageRaisedError) as raised:
        flow.run()

    assert type(raised.value.__cause__) is CouldntCheckError
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None and place.stage is Stage.RELEASE
    assert flow.backups.dumped == {}


def test_the_wardens_retry_asks_with_the_same_ask_id_and_never_dumps_a_stored_backup_again(flow):
    flow.report()
    flow.run_to(Stage.RELEASE)
    while not flow.backups.dumped:
        flow.step()
    flow.backups.unsure = 3
    with pytest.raises(StageRaisedError):
        flow.run()
    last = _release_replies(flow)[-1]
    flow.record.add(
        Retried(
            work=flow.work,
            stage=Stage.RELEASE,
            round=1,
            by=flow.warden,
            at=flow.now,
            call_name=last.call_name,
        )
    )

    assert flow.run().kind is StepKind.FINISHED

    asked = [ask_id for _, ask_id in flow.backups.asked]
    first, second = (backup_call.ask_id_of(flow.work_name(), database) for database in DATABASES)
    assert asked == [first, second, second, second, first, second]
    assert len(flow.backups.dumped) == 2


def test_the_lane_run_again_while_the_backup_is_open_starts_no_second_work(flow):
    flow.report()
    flow.later(days=1)

    assert flow.report() == ()
    assert len(flow.works()) == 1


def test_the_lane_run_again_after_the_nights_backup_starts_no_second_one(flow):
    flow.report()
    flow.run()
    flow.later(hours=2)

    assert flow.report() == ()
    flow.lane = flow.a_lane()
    assert flow.report() == ()
    assert len(flow.works()) == 1


def test_the_next_nights_backup_starts_a_new_work(flow):
    flow.report()
    flow.run()
    flow.later(days=1)

    [report] = flow.report()

    assert report.answer.taken is Taken.STORED
    assert len(flow.works()) == 2


def test_a_member_with_no_database_gets_a_line_and_no_work(flow):
    flow.footprints.names = ()

    [report] = flow.report()

    assert report.answer.taken is Taken.STORED
    assert flow.works() == ()
    [line] = [entry for entry in flow.member_record.entries(NAME) if type(entry) is Reported]
    assert (line.happened, line.kind) == (NO_DATABASE, None)
    flow.later(hours=1)
    assert flow.report() == ()


def test_a_footprint_that_cant_be_read_is_couldnt_check_and_tried_again(flow):
    flow.footprints.raises = ValueError("zz-reader-said")

    [report] = flow.report()

    assert (report.member, report.answer.taken) == (NAME, Taken.COULDNT_CHECK)
    assert "zz-reader-said" not in report.answer.reason
    flow.footprints.raises = None
    flow.later(seconds=CHECK_EVERY.total_seconds())
    [again] = flow.report()
    assert again.answer.taken is Taken.STORED


def test_the_lane_waits_between_runs(flow):
    flow.footprints.raises = ValueError("unread")
    flow.report()
    flow.later(minutes=5)

    assert flow.report() == ()


def test_a_member_whose_footprint_no_longer_names_a_database_raises_no_missed_night(flow):
    flow.report()
    flow.run()
    flow.footprints.names = ()
    flow.later(days=3)

    reports = flow.lane.report(flow.now)

    assert not [report for report in reports if type(report) is BackupMissed]


def test_a_retry_days_later_doesnt_make_the_nights_old_dump_fresh(flow):
    flow.report()
    started = flow.now
    flow.run_to(Stage.RELEASE)
    while not flow.backups.dumped:
        flow.step()
    flow.backups.unsure = 3
    with pytest.raises(StageRaisedError):
        flow.run()
    flow.later(days=3)
    last = _release_replies(flow)[-1]
    flow.record.add(
        Retried(
            work=flow.work,
            stage=Stage.RELEASE,
            round=1,
            by=flow.warden,
            at=flow.now,
            call_name=last.call_name,
        )
    )
    assert flow.run().kind is StepKind.FINISHED
    flow.later(hours=1)

    reports = flow.lane.report(flow.now)

    [missed] = [report for report in reports if type(report) is BackupMissed]
    assert missed.since == started


def test_it_says_whom_it_looked_at_whole_so_a_condition_thats_gone_closes(flow):
    flow.footprints.raises = OSError("zz")
    flow.report()
    assert flow.lane.looked == {None}

    flow.report()
    assert flow.lane.looked == set()

    flow.footprints.raises = None
    flow.later(hours=1)
    flow.report()
    assert flow.lane.looked == {None, NAME}
