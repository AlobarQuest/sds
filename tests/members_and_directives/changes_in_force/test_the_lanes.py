"""House rules 4 and 5, turned off for a member by the Warden's switch in its record and on again:
what each lane does. A switch that can't be read starts no restart and holds back no backup, and
each lane reports that it couldn't check."""

import pytest

from sds.intake.answers import Taken
from sds.intake.backup_lane import BackupReport
from sds.intake.restart_lane import AppDown, RestartReport, Then
from sds.record.errors import UnreadableEntryError
from tests.members_and_directives.backup.conftest import DATABASES, BackupFlow
from tests.members_and_directives.backup.conftest import NAME as BACKED_UP
from tests.members_and_directives.changes_in_force.conftest import switch
from tests.members_and_directives.restart.conftest import APP, NAME, RestartFlow

PRIVATE = "zz-a-rows-text"


class RaisesFirst:
    """The member's record, whose first read raises and each later one doesn't."""

    def __init__(self, record):
        self.record = record
        self.raised = False

    def entries(self, member):
        if not self.raised:
            self.raised = True
            raise UnreadableEntryError(PRIVATE)
        return self.record.entries(member)

    def add(self, entry):
        self.record.add(entry)


@pytest.fixture
def member_record(database):
    return database.member_record()


@pytest.fixture
def restarts(member_record):
    """House rule 4's lane over the member's record on PostgreSQL. The app is down."""
    flow = RestartFlow()
    flow.member_record = member_record
    flow.lane = flow.a_lane()
    return flow


@pytest.fixture
def backups(member_record):
    """House rule 5's lane over the member's record on PostgreSQL. A backup is due."""
    flow = BackupFlow()
    flow.member_record = member_record
    flow.lane = flow.a_lane()
    return flow


def test_house_rule_4_off_reports_the_app_and_restarts_nothing_until_its_on(restarts):
    flow = restarts
    flow.member_record.add(switch(4, 1, on=False, member=NAME))

    assert flow.report() == ()
    assert flow.downs == [AppDown(NAME, APP, Then.TURNED_OFF)]
    assert flow.works() == ()

    flow.member_record.add(switch(4, 2, on=True, member=NAME))
    flow.later(minutes=5)
    [report] = flow.report()

    assert flow.downs == [AppDown(NAME, APP, Then.RESTARTED)]
    assert report.answer.taken is Taken.STORED


def test_house_rule_5_off_backs_nothing_up_until_its_on(backups):
    flow = backups
    flow.member_record.add(switch(5, 1, on=False, member=BACKED_UP))

    assert flow.report() == ()
    assert flow.works() == ()

    flow.member_record.add(switch(5, 2, on=True, member=BACKED_UP))
    flow.later(hours=1)
    [report] = flow.report()

    assert report.answer.taken is Taken.STORED
    flow.run()
    assert [resource for resource, _ in flow.backups.asked] == list(DATABASES)


def test_each_rules_switch_leaves_the_other_rule_on(restarts, backups):
    record = restarts.member_record
    record.add(switch(5, 1, on=False, member=NAME))
    restarts.report()
    assert restarts.downs == [AppDown(NAME, APP, Then.RESTARTED)]

    record.add(switch(5, 2, on=True, member=BACKED_UP))
    record.add(switch(4, 1, on=False, member=BACKED_UP))
    [report] = backups.report()
    assert report.answer.taken is Taken.STORED


def test_a_switch_that_cant_be_read_reports_the_app_and_restarts_nothing(restarts):
    flow = restarts
    flow.lane = flow.a_lane(record=RaisesFirst(flow.member_record))

    [report] = flow.report()

    assert flow.downs == [AppDown(NAME, APP, Then.SWITCH_UNREAD)]
    assert type(report) is RestartReport and report.answer is not None
    assert (report.member, report.answer.taken) == (NAME, Taken.COULDNT_CHECK)
    assert "house rule 4" in report.answer.reason and PRIVATE not in report.answer.reason
    assert flow.works() == ()
    # What it couldn't check isn't looked at whole, so no alert of the member's ends.
    assert NAME not in flow.lane.looked

    flow.later(minutes=5)
    [report] = flow.report()
    assert report.answer.taken is Taken.STORED


def test_a_switch_that_cant_be_read_backs_up_and_is_reported(backups):
    flow = backups
    flow.lane = flow.a_lane(record=RaisesFirst(flow.member_record))

    unsure, stored = flow.report()

    assert type(unsure) is BackupReport
    assert (unsure.member, unsure.answer.taken) == (BACKED_UP, Taken.COULDNT_CHECK)
    assert "house rule 5" in unsure.answer.reason and PRIVATE not in unsure.answer.reason
    assert stored.answer.taken is Taken.STORED
    flow.run()
    assert [resource for resource, _ in flow.backups.asked] == list(DATABASES)
