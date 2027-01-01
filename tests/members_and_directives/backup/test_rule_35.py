"""Rule 35, for house rule 5's lane and for a backup's ask sent off the runner's loop. Under the
Warden's stop the lane starts no backup, whether the stop was set before the run or partway through
the members. A stop set while an ask is in flight lets it finish and keeps its reply, as the record
of what happened, and sends nothing new; once the stop is lifted, the next database is asked."""

import pytest

from sds.identity_and_secrets import backup_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.instance.off_the_loop import Background, StationOffTheLoop
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Replied
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch
from tests.members_and_directives.backup.conftest import (
    CLIENT,
    DATABASES,
    MEMBER,
    NAME,
    SECOND,
    SECONDS_NAME,
)

HOLDS = pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])


class Held:
    """Starts nothing until a test runs what it was given."""

    def __init__(self):
        self.waiting = []

    def __call__(self, run):
        self.waiting.append(run)


def off_the_loop(flow):
    held = Held()
    flow.modules = {
        SECRET_STORE: StationOffTheLoop(flow.modules[SECRET_STORE], Background(start=held))
    }
    return held


def backup_replies(flow):
    return [entry for entry in flow.of(Replied) if entry.stage is Stage.RELEASE]


@HOLDS
def test_rule_35_the_stop_holds_every_backup_until_its_lifted(flow, switch):
    flow.stop.switch = switch
    assert flow.report() == ()
    assert (flow.works(), flow.member_record.kept) == ((), [])

    flow.stop.switch = Switch.CLEAR
    flow.later(hours=1)
    flow.report()
    assert len(flow.works()) == 1


@HOLDS
def test_rule_35_a_stop_set_partway_through_the_members_holds_the_next_members_backup(flow, switch):
    """The stop is set as the first member's backup starts. The next member's starts once it's
    lifted."""
    flow.lane = flow.a_lane(members=lambda: Portfolio(CLIENT, [MEMBER, SECOND]))
    add = flow.record.add

    def set_as_a_backup_starts(entry):
        add(entry)
        flow.stop.switch = switch

    flow.record.add = set_as_a_backup_starts
    [started] = flow.report()
    assert started.member == NAME
    assert len(flow.works()) == 1

    flow.record.add = add
    flow.stop.switch = Switch.CLEAR
    flow.later(hours=1)
    [started] = flow.report()
    assert started.member == SECONDS_NAME
    assert len(flow.works()) == 2


def test_rule_35_a_stop_during_a_backups_ask_keeps_its_reply_and_sends_nothing_new(flow):
    held = off_the_loop(flow)
    flow.report()
    step = flow.run()
    assert step.kind is StepKind.WAITING
    [ask] = held.waiting

    flow.stop.switch = Switch.STOPPED
    held.waiting.pop()()
    ask_id = backup_call.ask_id_of(flow.work_name(), DATABASES[0])
    assert flow.backups.asked == [(DATABASES[0], ask_id)]
    step = flow.step()

    assert step.kind is StepKind.HELD
    [replied] = backup_replies(flow)
    assert replied.at == flow.now
    assert backup_call.read_reply(replied.reply.data, DATABASES[0], ask_id).backup is not None
    assert flow.step().kind is StepKind.HELD
    assert held.waiting == []
    assert len(flow.backups.asked) == 1


def test_rule_35_once_the_stop_is_lifted_the_next_database_is_asked(flow):
    held = off_the_loop(flow)
    flow.report()
    flow.run()
    flow.stop.switch = Switch.STOPPED
    held.waiting.pop()()
    flow.step()
    flow.stop.switch = Switch.CLEAR

    flow.run()
    held.waiting.pop()()

    assert [database for database, _ in flow.backups.asked] == list(DATABASES)
