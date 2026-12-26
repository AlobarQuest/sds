"""Rule 32: a setting that turns house rule 4 or 5 off stands, and a switch in the member's record
that says on never overrides it."""

import pytest

from sds.intake.restart_lane import AppDown, Then
from tests.members_and_directives.backup.conftest import BackupFlow
from tests.members_and_directives.changes_in_force.conftest import switch
from tests.members_and_directives.restart.conftest import APP, NAME, RestartFlow


@pytest.mark.parametrize("on", [True, False])
def test_rule_32_a_switch_never_turns_on_what_a_setting_turns_off(on):
    restarts, backups = RestartFlow(), BackupFlow()
    restarts.lane.off = backups.lane.off = frozenset({NAME.name})
    for rule, flow in ((4, restarts), (5, backups)):
        flow.member_record.add(switch(rule, 1, on=on, member=NAME))
        assert flow.report() == ()
        assert flow.works() == ()
    assert restarts.downs == [AppDown(NAME, APP, Then.TURNED_OFF)]
