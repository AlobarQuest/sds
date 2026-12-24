"""Rules 20 and 32, the health's settings: each has a safe default, and one outside the code's own
range for it, or that isn't a whole number, refuses the start by its name."""

import pytest

from sds.identity_and_secrets.secret_ages import ROTATION_AGE
from sds.landlord.settings import SettingError, settings_from
from tests.landlord.test_settings import GOOD


def test_rule_32_the_release_checks_settings_are_held_to_the_codes_own_and_empty_is_the_default():
    limit, address = "SDS_LANDLORD_RELEASE_LIMIT_SECONDS", "SDS_LANDLORD_RELEASES_ADDRESS"
    raw = "https://raw.githubusercontent.com/made-up/sds"
    for name, good in ((limit, "3600"), (limit, "604800"), (address, f"{raw}/main/a/b.toml")):
        settings_from(GOOD | {name: good})
    assert settings_from(GOOD | {limit: "", address: ""}) == settings_from(GOOD)
    bad = (
        (limit, ("3599", "604801", "x")),
        (
            address,
            (
                f"{raw}/main",
                f"{raw}/main/../b.toml",
                f"{raw}/main/b.toml?token=x",
                "http://raw.githubusercontent.com/made-up/sds/main/b.toml",
                "https://releases.example.test/made-up/sds/main/b.toml",
            ),
        ),
    )
    for name, values in bad:
        for value in values:
            with pytest.raises(SettingError) as refused:
                settings_from(GOOD | {name: value})
            assert refused.value.settings == (name,)


def test_rule_32_a_credentials_age_may_only_be_shortened_and_empty_is_the_rotation_age():
    name = "SDS_LANDLORD_CREDENTIAL_AGE_DAYS"
    assert settings_from(GOOD).credential_age_days == ROTATION_AGE.days == 90
    assert settings_from(GOOD | {name: ""}) == settings_from(GOOD)
    assert settings_from(GOOD | {name: "1"}).credential_age_days == 1
    for bad in ("0", "91", "x", "-1", "1.5"):
        with pytest.raises(SettingError) as refused:
            settings_from(GOOD | {name: bad})
        assert refused.value.settings == (name,)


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
