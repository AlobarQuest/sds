"""House rule 5 switched on again for a member, over the lane and the real stages: a backup starts
on the lane's next run, whatever became of the backup due before the switch, and a missed backup is
counted from the later of the last good backup and the switch, never over the time the rule was
off."""

from datetime import datetime
from typing import cast

import pytest

from sds.decide.stage import DecideStage
from sds.intake.answers import Taken
from sds.intake.backup_lane import BackupMissed, BackupReport
from sds.members_and_directives.coverage import Known
from sds.members_and_directives.house_rules import TurnedOff
from sds.members_and_directives.kinds_of_change import HOUSE_RULE_KINDS, KINDS_OF_CHANGE
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import StageContract
from sds.orchestrator.stages import Stage
from sds.record.changes_in_force import rules_turned_off
from sds.record.errors import UnreadableEntryError
from sds.record.member_parts import HouseRuleSwitched
from sds.record.samples import WARDEN
from tests.members_and_directives.backup.conftest import DATABASES, MEMBER, NAME, BackupFlow


class ReadsTheSwitches:
    """What's known of the member: only its switches, as its record holds them."""

    def __init__(self, record):
        self.record = record

    def read(self, client, member):
        off = rules_turned_off(self.record.entries(NAME))
        turned_off = tuple(TurnedOff(MEMBER, rule) for rule in off)
        return MEMBER, Known(
            directives=(), house_rule_kinds=HOUSE_RULE_KINDS, turned_off=turned_off
        )


class Switched(BackupFlow):
    def __init__(self):
        super().__init__()
        self.switches = 0
        decide = DecideStage(
            kinds=frozenset(KINDS_OF_CHANGE), reads=ReadsTheSwitches(self.member_record)
        )
        self.joined[Stage.DECIDE] = cast(StageContract, decide)

    def switch(self, on) -> datetime:
        self.switches += 1
        self.member_record.add(
            HouseRuleSwitched(
                member=NAME,
                rule=5,
                number=self.switches,
                on=on,
                reason="the Warden and the client agreed it",
                by=WARDEN,
                at=self.now,
            )
        )
        return self.now

    def missed(self):
        return [each for each in self.lane.report(self.now) if type(each) is BackupMissed]


@pytest.fixture
def flow():
    return Switched()


def starts_one(flow):
    [report] = flow.report()
    assert type(report) is BackupReport
    assert report.answer.taken is Taken.STORED
    assert flow.run().kind is StepKind.FINISHED


def test_house_rule_5_on_again_backs_up_the_day_its_backup_ended_as_nothing_needed(flow):
    flow.report()
    flow.switch(on=False)
    assert flow.run().kind is StepKind.FINISHED
    assert flow.line_at(Stage.DECIDE).outcome is Outcome.NOTHING_NEEDED
    assert flow.backups.asked == []

    flow.later(hours=1)
    flow.switch(on=True)
    flow.later(minutes=30)
    starts_one(flow)

    assert [resource for resource, _ in flow.backups.asked] == list(DATABASES)
    assert len(flow.works()) == 2
    # One backup answers one switch: the next runs start none until the next night's is due.
    flow.later(hours=1)
    assert flow.report() == ()
    flow.later(days=1)
    starts_one(flow)


def test_house_rule_5_each_switch_on_again_in_a_day_starts_its_own_backup(flow):
    starts_one(flow)
    for backups in (2, 3):
        flow.later(hours=1)
        flow.switch(on=False)
        flow.later(hours=1)
        assert flow.report() == ()
        flow.switch(on=True)
        flow.later(hours=1)
        starts_one(flow)
        assert len(flow.works()) == backups


def test_house_rule_5_on_again_waits_for_a_backup_thats_still_open(flow):
    flow.report()
    flow.later(minutes=10)
    flow.switch(on=False)
    flow.switch(on=True)
    flow.later(hours=1)
    assert flow.report() == ()
    assert flow.run().kind is StepKind.FINISHED

    flow.later(hours=1)
    starts_one(flow)
    assert len(flow.works()) == 2


def test_house_rule_5_no_missed_backup_is_raised_for_the_time_it_was_off(flow):
    starts_one(flow)
    flow.switch(on=False)
    flow.later(days=10)
    assert flow.missed() == []

    on = flow.switch(on=True)
    flow.later(hours=1)
    assert flow.missed() == []
    flow.later(days=1)
    assert flow.missed() == []
    flow.later(hours=1, minutes=1)
    [missed] = flow.missed()
    assert (missed.member, missed.since) == (NAME, on)


def test_house_rule_5_a_backup_that_was_never_needed_is_never_the_last_good_one(flow):
    """The member's one backup ended as nothing needed, so what's missed counts from the switch."""
    flow.report()
    flow.switch(on=False)
    flow.run()
    flow.later(days=5)
    on = flow.switch(on=True)
    flow.backups.refuse = True
    flow.later(hours=1)
    [report] = flow.report()
    assert type(report) is BackupReport
    assert flow.run().kind is StepKind.STUCK

    flow.later(days=1, hours=1, minutes=1)
    [missed] = flow.missed()
    assert missed.since == on


def test_house_rule_5_a_backup_after_the_switch_is_what_missed_counts_from(flow):
    starts_one(flow)
    flow.switch(on=False)
    flow.later(days=3)
    flow.switch(on=True)
    flow.later(hours=1)
    started = flow.now
    starts_one(flow)

    flow.backups.refuse = True
    flow.later(days=1)
    flow.report()
    flow.run()
    flow.later(hours=2, minutes=1)
    [missed] = flow.missed()
    assert missed.since == started


def test_house_rule_5_a_switch_that_cant_be_read_raises_no_missed_backup(flow):
    """The rule may have been off until now, so whether one was missed couldn't be checked."""
    starts_one(flow)
    flow.switch(on=False)
    flow.later(days=3)
    flow.switch(on=True)
    record = flow.member_record

    class CantRead:
        def entries(self, member):
            raise UnreadableEntryError("made up")

        def add(self, entry):
            record.add(entry)

    flow.lane = flow.a_lane(record=CantRead())
    flow.later(hours=1)
    unsure, *others = flow.lane.report(flow.now)
    assert unsure.answer.taken is Taken.COULDNT_CHECK
    assert [each for each in others if type(each) is BackupMissed] == []


@pytest.mark.parametrize("minutes", [0, 1], ids=["within the grace", "past it"])
def test_house_rule_5_with_no_backup_ever_started_missed_counts_from_the_switch(flow, minutes):
    """The lane didn't run for a night after the switch, as when the instance is down."""
    flow.switch(on=False)
    on = flow.switch(on=True)
    flow.later(days=1, hours=2, minutes=minutes)
    assert [each.since for each in flow.missed()] == [on] * minutes
