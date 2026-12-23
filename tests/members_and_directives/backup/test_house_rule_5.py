"""House rule 5, end to end: a member is backed up at least nightly. The lane reports the member's
backup that's due as a fact in its record, which starts the work at Intake; Propose's version is
the module's and may touch the member's databases; Decide approves it under house rule 5, a
machine's approval (rule 31); Make and Verify need nothing; Release backs up each database, with
the reply in the record; Watch and report names each database backed up, with its time and size. A
member the rule is turned off for isn't backed up, and a missed night raises an alert."""

from sds.identity_and_secrets import backup_call
from sds.intake.answers import Taken
from sds.intake.backup_lane import NONE_READY, BackupMissed, BackupReport
from sds.intake.kinds_of_fact import BACKUP_DUE
from sds.members_and_directives.kinds_of_change import BACKUP
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import AcceptedByCheck, Outcome, Proposed, Replied
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from sds.record.member_entries import Reported
from tests.members_and_directives.backup.conftest import DATABASES, DUE, NAME, NOW, SIZE


def test_house_rule_5_a_member_is_backed_up_through_all_seven_stages(flow):
    [report] = flow.report()

    assert type(report) is BackupReport
    assert report.answer.taken is Taken.STORED
    [reported] = [entry for entry in flow.member_record.entries(NAME) if type(entry) is Reported]
    assert (reported.kind, reported.values) == (
        BACKUP_DUE.name,
        (("databases", ", ".join(DATABASES)),),
    )
    assert flow.run().kind is StepKind.FINISHED
    assert sorted(backup.resource for backup in flow.backups.dumped.values()) == sorted(DATABASES)
    assert [flow.line_at(stage).outcome for stage in Stage] == [
        Outcome.DONE,
        Outcome.DONE,
        Outcome.DONE,
        Outcome.NOTHING_NEEDED,
        Outcome.NOTHING_NEEDED,
        Outcome.DONE,
        Outcome.DONE,
    ]
    assert flow.of(AcceptedByCheck)
    watch = flow.line_at(Stage.WATCH_AND_REPORT).line
    for database in DATABASES:
        assert f"the database {database} at {NOW.isoformat()}, {SIZE} bytes" in watch


def test_house_rule_5_the_version_is_the_modules_and_decide_names_house_rule_5(flow):
    flow.report()
    flow.run()

    [proposed] = flow.of(Proposed)
    assert proposed.by.kind is ActorKind.MODULE
    assert proposed.version.kind == BACKUP.name
    assert proposed.version.may_touch.items == tuple((ItemKind.DATABASE, db) for db in DATABASES)
    decide = flow.line_at(Stage.DECIDE)
    assert APPROVED_BY.read(decide.facts) is Approval.A_HOUSE_RULE
    assert "house rule 5" in decide.line


def test_house_rule_5_each_backups_time_size_checksum_and_key_are_in_the_record(flow):
    flow.report()
    flow.run()

    for database in DATABASES:
        ask_id = backup_call.ask_id_of(flow.work_name(), database)
        [replied] = [
            entry
            for entry in flow.of(Replied)
            if entry.stage is Stage.RELEASE
            and backup_call.read_reply(entry.reply.data, database, ask_id).backup is not None
        ]
        backup = backup_call.read_reply(replied.reply.data, database, ask_id).backup
        assert backup == flow.backups.dumped[ask_id]
        assert replied.reply.acted_on == (NAME.name,)


def test_house_rule_5_turned_off_for_the_member_backs_nothing_up(flow):
    flow.lane = flow.a_lane(off=frozenset({NAME.name}))

    assert flow.report() == ()
    assert flow.works() == ()
    assert flow.backups.asked == []


def test_house_rule_5_before_the_first_backup_time_nothing_is_due_until_it_comes(flow):
    flow.now = DUE.replace(hour=1)
    [report] = flow.report()

    assert report.answer.taken is Taken.STORED
    assert "2026-12-16T02:00:00+00:00" in report.answer.work


def test_house_rule_5_a_missed_night_raises_an_alert(flow):
    flow.report()
    flow.run()
    last_good = flow.line_at(Stage.RELEASE).at
    flow.later(days=1, hours=2, minutes=1)
    flow.backups.refuse = True
    flow.report()
    flow.run()

    flow.later(hours=1)
    reports = flow.lane.report(flow.now)

    [missed] = [report for report in reports if type(report) is BackupMissed]
    assert missed.member == NAME
    assert missed.since == last_good


def test_house_rule_5_a_night_within_the_grace_raises_nothing(flow):
    flow.report()
    flow.run()
    flow.later(days=1, hours=1)

    reports = flow.lane.report(flow.now)

    assert not [report for report in reports if type(report) is BackupMissed]


def test_house_rule_5_a_database_that_isnt_ready_never_stops_the_others_backup(flow):
    ready, not_ready = DATABASES
    flow.footprints.not_ready = (not_ready,)

    [report] = flow.report()

    assert report.answer.taken is Taken.STORED
    assert flow.run().kind is StepKind.FINISHED
    assert [resource for resource, _ in flow.backups.asked] == [ready]
    watch = flow.line_at(Stage.WATCH_AND_REPORT).line
    assert ready in watch and not_ready not in watch


def test_house_rule_5_a_member_with_no_database_ready_raises_no_missed_night_and_says_why(flow):
    flow.report()
    flow.run()
    flow.footprints.not_ready = DATABASES
    flow.later(days=3)

    [report] = flow.report()

    assert type(report) is BackupReport
    assert report.answer.taken is Taken.STORED
    assert len(flow.works()) == 1
    *_, line = flow.member_record.entries(NAME)
    assert (line.kind, line.happened) == (None, NONE_READY)
    assert flow.lane.looked == {None, NAME}
