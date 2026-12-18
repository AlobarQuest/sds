"""Rule 20: the instance checks an exposed credential's settings when it starts, refuses to start on
a bad one, and names it."""

import pytest

from sds.intake.exposure_settings import (
    EXPOSURE_RAISED_AGAIN_EVERY,
    EXPOSURE_RAISED_AGAIN_EVERY_FOR,
    EXPOSURE_TELLS_THE_WARDEN,
    EXPOSURE_WARDEN_NOT_TOLD_FOR,
)


def test_rule_20_good_values_are_read(read):
    settings = read(
        **{
            EXPOSURE_RAISED_AGAIN_EVERY_FOR.name: '{ "member-1" = 3600 }',
            EXPOSURE_WARDEN_NOT_TOLD_FOR.name: '["member-2"]',
        }
    )

    assert settings.value_of(EXPOSURE_RAISED_AGAIN_EVERY) == 86400
    assert settings.value_of(EXPOSURE_RAISED_AGAIN_EVERY_FOR) == {"member-1": 3600}
    assert settings.value_of(EXPOSURE_TELLS_THE_WARDEN) is True
    assert settings.value_of(EXPOSURE_WARDEN_NOT_TOLD_FOR) == frozenset({"member-2"})


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (EXPOSURE_RAISED_AGAIN_EVERY, "0"),
        (EXPOSURE_RAISED_AGAIN_EVERY, None),
        (EXPOSURE_RAISED_AGAIN_EVERY_FOR, "[]"),
        (EXPOSURE_RAISED_AGAIN_EVERY_FOR, '{ "member-1" = "daily" }'),
        (EXPOSURE_RAISED_AGAIN_EVERY_FOR, None),
        (EXPOSURE_TELLS_THE_WARDEN, '"yes"'),
        (EXPOSURE_TELLS_THE_WARDEN, None),
        (EXPOSURE_WARDEN_NOT_TOLD_FOR, '"member-1"'),
    ],
)
def test_rule_20_a_bad_or_missing_value_refuses_the_start_naming_the_setting(
    refused, setting, value
):
    assert [problem.split(":")[0] for problem in refused(**{setting.name: value})] == [setting.name]
