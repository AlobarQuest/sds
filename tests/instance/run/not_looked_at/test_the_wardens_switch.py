"""An alert of a house rule's lane ends once the Warden turns the rule off for the member."""

from sds.instance.alert_keys import backup_key
from tests.members_and_directives.backup.conftest import NAME, BackupFlow
from tests.members_and_directives.changes_in_force.conftest import switch


def test_a_missed_backup_ends_when_house_rule_5_is_turned_off(looked):
    flow = BackupFlow()
    runs = looked(flow)
    key = backup_key(runs.instance, NAME)
    flow.report()
    flow.run()
    runs.look(days=1, hours=2, minutes=1)
    assert runs.statuses(key) == ["firing"]

    flow.member_record.add(switch(5, 1, on=False, member=NAME))
    runs.look(hours=1)

    assert runs.statuses(key) == ["firing", "resolved"]
