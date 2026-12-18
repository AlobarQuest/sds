"""Rule 32: a setting can only narrow. An exposed credential is raised again at least daily, the
code's default and most, and a member's own interval is in the code's range too."""

import pytest

from sds.intake.exposure_settings import (
    EXPOSURE_RAISED_AGAIN_EVERY,
    EXPOSURE_RAISED_AGAIN_EVERY_FOR,
    RAISED_AGAIN_EVERY,
)

DAILY = int(RAISED_AGAIN_EVERY.total_seconds())


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        (EXPOSURE_RAISED_AGAIN_EVERY, str(DAILY + 1)),
        (EXPOSURE_RAISED_AGAIN_EVERY, "59"),
        (EXPOSURE_RAISED_AGAIN_EVERY_FOR, f'{{ "member-1" = {DAILY + 1} }}'),
        (EXPOSURE_RAISED_AGAIN_EVERY_FOR, '{ "member-1" = 0 }'),
    ],
    ids=["less often than daily", "too often", "a member's less often", "a member's zero"],
)
def test_rule_32_an_interval_outside_the_codes_range_refuses(refused, setting, value):
    (problem,) = refused(**{setting.name: value})
    assert problem.startswith(f"{setting.name}: it's outside what the code allows")
