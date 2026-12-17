"""House rule 4's settings are read and checked at the instance's start (rule 20): each is named
when it's refused, and each can only narrow (rule 32)."""

import pytest

from sds.instance.kinds import WrongTypeError
from sds.instance.settings import SettingsRefusedError
from sds.intake.restart_settings import (
    HOUSE_RULE_4_OFF,
    RESTART_ATTEMPTS,
    RESTART_LANE_EVERY,
    RESTART_WINDOW,
)


def test_good_values_are_read(read):
    settings = read(**{HOUSE_RULE_4_OFF.name: '["member-a", "member-b"]'})

    assert settings.value_of(HOUSE_RULE_4_OFF) == frozenset({"member-a", "member-b"})
    assert settings.value_of(RESTART_LANE_EVERY) == 300
    assert settings.value_of(RESTART_ATTEMPTS) == 3
    assert settings.value_of(RESTART_WINDOW) == 3600


def test_zero_attempts_is_allowed_and_starts_none(read):
    assert read(**{RESTART_ATTEMPTS.name: "0"}).value_of(RESTART_ATTEMPTS) == 0


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (HOUSE_RULE_4_OFF, '"member-a"'),
        (HOUSE_RULE_4_OFF, '["member a"]'),
        (HOUSE_RULE_4_OFF, '["member-a", "member-a"]'),
        (RESTART_LANE_EVERY, "5"),
        (RESTART_ATTEMPTS, "21"),
        (RESTART_WINDOW, "0"),
        (RESTART_WINDOW, None),
    ],
)
def test_a_bad_or_missing_value_refuses_the_start_naming_the_setting(read, setting, value):
    with pytest.raises(SettingsRefusedError) as refused:
        read(**{setting.name: value})

    assert [problem.split(":")[0] for problem in refused.value.problems] == [setting.name]


def test_a_list_of_names_is_text_each_once():
    with pytest.raises(WrongTypeError):
        HOUSE_RULE_4_OFF.typed(["member-a", 4])
    assert HOUSE_RULE_4_OFF.allows(frozenset())
