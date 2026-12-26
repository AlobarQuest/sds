"""House rule 4 switched on again for a member whose app is down: the lane says so once, and never
for a switch it couldn't read."""

from sds.intake.restart_lane import AppDown, OnAgain, Then
from sds.record.errors import UnreadableEntryError
from tests.members_and_directives.changes_in_force.conftest import switch
from tests.members_and_directives.restart.conftest import APP, NAME, RestartFlow


def test_house_rule_4_a_switch_that_cant_be_read_is_never_said_to_be_on_again(monkeypatch):
    """Nor with no restarts allowed, which the lane looks at before the switch."""
    flow = RestartFlow()
    record = flow.member_record
    record.add(switch(4, 1, on=False, member=NAME))
    assert flow.lane.report(flow.now) == (AppDown(NAME, APP, Then.TURNED_OFF),)
    flow.lane.attempts = 0

    def cant(_member):
        raise UnreadableEntryError("made up")

    with monkeypatch.context() as unreadable:
        unreadable.setattr(record, "entries", cant)
        flow.later(minutes=5)
        assert flow.lane.report(flow.now) == (AppDown(NAME, APP, Then.NO_ATTEMPTS),)

    # Once it can be read, and the rule is on, it's said once.
    record.add(switch(4, 2, on=True, member=NAME))
    down = AppDown(NAME, APP, Then.NO_ATTEMPTS)
    for expected in ((OnAgain(NAME), down), (down,)):
        flow.later(minutes=5)
        assert flow.lane.report(flow.now) == expected
