"""House rule 2's settings are read and checked at the instance's start (rule 20): each is named
when it's refused, and each can only narrow (rule 32)."""

import pytest

from sds.instance.settings import SettingsRefusedError
from sds.intake.rotation_settings import ROTATION_AGE, ROTATION_LANE_EVERY


def test_good_values_are_read(read):
    settings = read()

    assert settings.value_of(ROTATION_AGE) == 90 * 24 * 60 * 60
    assert settings.value_of(ROTATION_LANE_EVERY) == 3600


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (ROTATION_AGE, "0"),
        (ROTATION_AGE, str(90 * 24 * 60 * 60 + 1)),
        (ROTATION_AGE, None),
        (ROTATION_LANE_EVERY, "5"),
        (ROTATION_LANE_EVERY, None),
    ],
)
def test_a_bad_or_missing_value_refuses_the_start_naming_the_setting(read, setting, value):
    with pytest.raises(SettingsRefusedError) as refused:
        read(**{setting.name: value})

    assert [problem.split(":")[0] for problem in refused.value.problems] == [setting.name]
