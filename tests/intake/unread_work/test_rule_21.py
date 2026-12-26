"""Rule 21: one work that can't be read holds back its own member alone, and the report names it.
When it can't be said whose it is, the lanes go on for every member and a report says so, but a held
update stays couldn't check, since that's never a lift of a hold (rule 36)."""

import pytest

from sds.intake.answers import Taken
from sds.intake.backup_lane import BackupReport
from sds.intake.restart_lane import RestartReport, Then
from sds.members_and_directives.kinds_of_change import BACKUP, RESTART
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.held_updates import HeldUpdatesOnTheRecord
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from tests.intake.unread_work.conftest import UNREAD, A, B, C
from tests.members_and_directives.changes_in_force.conftest import switch


def unread(reports, kind):
    """The one report that couldn't check, whose reason names the work and repeats no row."""
    [report] = [
        each
        for each in reports
        if isinstance(each, kind) and each.answer.taken is Taken.COULDNT_CHECK
    ]
    assert UNREAD in report.answer.reason
    assert "zz-a-row-said" not in report.answer.reason
    return report


def test_rule_21_an_unread_work_holds_back_its_own_members_restart_alone(flow):
    report = unread(flow.report(), RestartReport)

    assert report.member == B
    assert flow.started(RESTART) == [A.name, C.name]
    assert [(down.member, down.then) for down in flow.downs] == [
        (A, Then.RESTARTED),
        (B, Then.COULDNT_CHECK),
        (C, Then.RESTARTED),
    ]


def test_rule_21_an_unread_work_holds_back_its_own_members_backup_alone(flow):
    report = unread(flow.backups.report(flow.now), BackupReport)

    assert report.member == B
    assert flow.started(BACKUP) == [A.name, C.name]


def test_rule_21_with_house_rule_5_off_an_unread_backup_of_the_member_is_still_reported(flow):
    """Its alert ends only once the work can be read, and the member's backup still doesn't run."""
    flow.member_record.add(switch(5, 1, on=False, member=B))

    report = unread(flow.backups.report(flow.now), BackupReport)

    assert report.member == B
    assert flow.started(BACKUP) == [A.name, C.name]


def test_rule_21_an_unread_work_holds_back_its_own_members_updates_alone(flow):
    held = HeldUpdatesOnTheRecord(flow.record)

    assert (held.held_updates(A), held.held_updates(C)) == ((), ())
    with pytest.raises(UnreadableEntryError):
        held.held_updates(B)


@pytest.mark.parametrize("kind", ["a security patch", RESTART.name], ids=["an update", "a restart"])
def test_rule_21_at_release_an_unread_work_holds_back_its_own_member_alone(flow, kind):
    # The scripted Release, since no work here was accepted.
    del flow.joined[Stage.RELEASE]
    theirs, own = flow.adds("theirs", A, kind), flow.adds("its own", B, kind)

    waits = flow.orchestrator.step(own, flow.now)
    assert (waits.kind, UNREAD in waits.reason) == (StepKind.WAITING, True)
    assert flow.orchestrator.step(theirs, flow.now).kind is StepKind.RAN


def test_rule_21_with_no_one_to_say_whose_it_is_the_lanes_go_on_and_a_report_says_so(flow):
    flow.record.whose = False

    restarts, backups = flow.report(), flow.backups.report(flow.now)

    for report in (unread(restarts, RestartReport), unread(backups, BackupReport)):
        assert report.member is None
        assert report.answer is not None
        assert "nor whose it is" in report.answer.reason
    everyone = [A.name, B.name, C.name]
    assert (flow.started(RESTART), flow.started(BACKUP)) == (everyone, everyone)


def test_rule_21_with_no_one_to_say_whose_it_is_a_restart_goes_on_and_a_release_waits(flow):
    flow.record.whose = False
    restart, update = flow.adds("restart", A, RESTART.name), flow.adds("update", C)

    assert flow.orchestrator.step(update, flow.now).kind is StepKind.WAITING
    assert flow.why_waits(restart) is None
    for member in (A, B, C):
        with pytest.raises(UnreadableEntryError):
            HeldUpdatesOnTheRecord(flow.record).held_updates(member)


def test_rule_21_a_run_whose_database_doesnt_answer_starts_nothing_for_anyone(flow):
    def no_answer(work):
        raise ConnectionError("zz-database-said")

    flow.record.entries = no_answer
    flow.report()
    [report] = flow.backups.report(flow.now)

    assert (report.member, report.answer.taken) == (None, Taken.COULDNT_CHECK)
    assert (flow.started(RESTART), flow.started(BACKUP)) == ([], [])
    assert [down.then for down in flow.downs] == [Then.COULDNT_CHECK] * 3
