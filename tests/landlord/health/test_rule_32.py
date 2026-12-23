"""Rules 20 and 32, the health's settings: each has a safe default, and one outside the code's own
range for it, or that isn't a whole number, refuses the start by its name."""

import pytest

from sds.landlord.settings import SettingError, settings_from
from tests.landlord.test_settings import GOOD


@pytest.mark.parametrize(
    ("name", "least", "most"),
    [
        ("SDS_LANDLORD_CHECK_SECONDS", 10, 120),
        ("SDS_LANDLORD_STALE_SECONDS", 300, 900),
        ("SDS_LANDLORD_REAPER_SECONDS", 60, 900),
        ("SDS_LANDLORD_DISK_FREE_MIB", 1024, 1024 * 1024),
        ("SDS_LANDLORD_HEARTBEAT_SECONDS", 30, 300),
    ],
)
def test_rule_32_a_health_setting_outside_the_codes_own_range_refuses_the_start(name, least, most):
    for good in (least, most):
        settings_from(GOOD | {name: str(good)})
    for bad in (str(least - 1), str(most + 1), "0", "x", ""):
        with pytest.raises(SettingError) as refused:
            settings_from(GOOD | {name: bad})
        assert refused.value.settings == (name,)
