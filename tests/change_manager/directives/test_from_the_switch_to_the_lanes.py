"""The Warden switches house rule 4 or 5 off, on, and off again for one member, through the real
pages, the instance's real paths, and a member's record on PostgreSQL. Each switch is one more entry
beside every earlier one, and the restart lane, the backup lane, and Decide then do what the newest
says."""

import pytest

from sds.change_manager.directive_text import HOUSE_RULE_OFF_TEXT
from sds.change_manager.house_rule_pages import WARDENS_DIRECTIVES_PATH
from sds.change_manager.house_rule_text import RULE_TEXT
from sds.instance.web.wire import HOUSE_RULE, REASON
from sds.intake.answers import Taken
from sds.intake.backup_lane import BackupReport
from sds.intake.restart_lane import AppDown, Then
from sds.members_and_directives.kinds_of_change import BACKUP, RESTART
from sds.members_and_directives.on_the_record import MembersOnTheRecord
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import Approval
from sds.record.member_parts import HouseRuleSwitched
from sds.record.onboardings import Onboardings
from sds.record.postgres_record import PostgresMemberList
from sds.record.samples import NOON
from tests.change_manager.conftest import calls_the_real_instance
from tests.change_manager.directives.conftest import recorded
from tests.instance.web.parts.conftest import THE_CLIENT, THE_WARDEN
from tests.instance.web.wardens_read.conftest import Counts
from tests.members_and_directives.backup.conftest import DATABASES, BackupFlow
from tests.members_and_directives.changes_in_force.conftest import (
    THE_NAME,
    new_database,
    onboard,
    server,
)
from tests.members_and_directives.changes_in_force.test_rule_1 import decided
from tests.members_and_directives.on_the_record.conftest import never_deployed
from tests.members_and_directives.restart.conftest import APP, NAME, RestartFlow
from tests.orchestrator.propose.fact.conftest import THE_MEMBER

__all__ = ["new_database", "server"]


class Switches:
    """The Warden's page and the client's, for one member and one house rule, at an instance whose
    time is `clock`'s. Each switch goes through the page's own form."""

    def __init__(self, browsers, member_record, member, rule, clock):
        self.client, self.warden = browsers
        self.record, self.member, self.rule, self.clock = member_record, member, rule, clock
        self.made = 0

    def switch(self, on):
        self.made += 1
        number, why = self.made, f"reason {self.made}"
        earlier = self.record.entries(self.member)
        typed = {HOUSE_RULE: str(self.rule), REASON: why}
        assert recorded(self.warden.post(self.warden.fields(**typed)), WARDENS_DIRECTIVES_PATH)

        state = "On" if on else "Off"
        said = f"{RULE_TEXT[self.rule]}: {state}. Times changed: {number}."
        assert said in self.warden.page().text
        shown = self.client.page().text
        assert (HOUSE_RULE_OFF_TEXT[self.rule] in shown) is not on
        assert why not in shown

        # Every earlier entry is still there, with this one after them.
        *before, added = self.record.entries(self.member)
        assert tuple(before) == earlier
        assert added == HouseRuleSwitched(
            member=self.member,
            rule=self.rule,
            number=number,
            on=on,
            reason=why,
            by=THE_WARDEN,
            at=self.clock(),
        )
        assert added.at == self.clock()


@pytest.fixture
def database(new_database):
    return new_database().in_service()


@pytest.fixture
def listed(database):
    return PostgresMemberList(database.engine("running"))


@pytest.fixture
def member_record(database):
    return database.member_record()


@pytest.fixture
def switches_of(
    record, member_record, listed, token, wardens_token, credential_text, placed, browser_of
):
    def of(member, rule, clock):
        onboard(member_record, member)
        caller = calls_the_real_instance(
            record,
            Onboardings(member.client, member_record, listed),
            credential_text,
            placed,
            checker=Counts(token, THE_CLIENT),
            wardens_checker=Counts(wardens_token, THE_WARDEN),
            clock=clock,
        )
        browsers = browser_of(caller), browser_of(caller, warden=True)
        return Switches(browsers, member_record, member, rule, clock)

    return of


def test_the_restart_lane_does_what_the_newest_switch_says(switches_of, member_record):
    flow = RestartFlow()
    flow.member_record = member_record
    flow.lane = flow.a_lane()
    page = switches_of(NAME, 4, lambda: flow.now)

    page.switch(on=False)
    assert flow.report() == ()
    assert flow.downs == [AppDown(NAME, APP, Then.TURNED_OFF)]

    flow.later(minutes=5)
    page.switch(on=True)
    [report] = flow.report()
    assert report.answer is not None and report.answer.taken is Taken.STORED
    assert flow.downs == [AppDown(NAME, APP, Then.RESTARTED)]
    flow.run()
    assert [resource for resource, _ in flow.restarts.asked] == [APP]

    flow.app.up = False
    flow.later(minutes=30)
    page.switch(on=False)
    assert flow.report() == ()
    assert flow.downs == [AppDown(NAME, APP, Then.TURNED_OFF)]
    assert len(flow.works()) == 1


def test_the_backup_lane_does_what_the_newest_switch_says(switches_of, member_record):
    flow = BackupFlow()
    flow.member_record = member_record
    flow.lane = flow.a_lane()
    page = switches_of(NAME, 5, lambda: flow.now)

    page.switch(on=False)
    assert flow.report() == ()

    flow.later(hours=5)
    page.switch(on=True)
    flow.later(hours=1)
    [report] = flow.report()
    assert type(report) is BackupReport and report.answer.taken is Taken.STORED
    assert flow.run().kind is StepKind.FINISHED
    assert [resource for resource, _ in flow.backups.asked] == list(DATABASES)

    page.switch(on=False)
    flow.later(days=3)
    assert flow.report() == ()
    assert len(flow.works()) == 1


@pytest.mark.parametrize(("rule", "kind"), [(4, RESTART), (5, BACKUP)])
def test_decide_approves_a_house_rules_work_only_while_the_rule_is_on(
    switches_of, member_record, listed, rule, kind
):
    page = switches_of(THE_NAME, rule, lambda: NOON)
    reads = MembersOnTheRecord(member_record, listed, THE_MEMBER.client, never_deployed)
    assert decided(reads, kind) is Approval.A_HOUSE_RULE
    for on in (False, True, False):
        page.switch(on)
        assert decided(reads, kind) is (Approval.A_HOUSE_RULE if on else Outcome.NOTHING_NEEDED)
