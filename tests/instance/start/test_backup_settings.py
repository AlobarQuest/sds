"""House rule 5's settings are read and checked at the instance's start (rule 20): each is named
when it's refused, and each can only narrow (rule 32)."""

import pytest

from sds.instance.settings import SettingsRefusedError
from sds.intake.backup_settings import BACKUP_AT, BACKUP_GRACE, HOUSE_RULE_5_OFF


def test_good_values_are_read(read):
    settings = read(**{HOUSE_RULE_5_OFF.name: '["member-a"]', BACKUP_AT.name: "0"})

    assert settings.value_of(HOUSE_RULE_5_OFF) == frozenset({"member-a"})
    assert settings.value_of(BACKUP_AT) == 0
    assert settings.value_of(BACKUP_GRACE) == 7200


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (HOUSE_RULE_5_OFF, '"member-a"'),
        (HOUSE_RULE_5_OFF, '["member a"]'),
        (BACKUP_AT, "1440"),
        (BACKUP_AT, "-1"),
        (BACKUP_AT, '"02:00"'),
        (BACKUP_GRACE, "43201"),
        (BACKUP_GRACE, None),
    ],
)
def test_a_bad_or_missing_value_refuses_the_start_naming_the_setting(read, setting, value):
    with pytest.raises(SettingsRefusedError) as refused:
        read(**{setting.name: value})

    assert [problem.split(":")[0] for problem in refused.value.problems] == [setting.name]
