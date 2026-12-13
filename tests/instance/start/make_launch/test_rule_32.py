"""Rule 32 for Make's launch settings: each narrows the landlord contract's bound and never widens
it, and one that can't be read refuses."""

import pytest

from sds.identity_and_secrets.landlord_launch import (
    LONGEST_TIME_LIMIT_S,
    MOST_CPU_MILLICORES,
    MOST_MEMORY_MIB,
)
from sds.make.launch_settings import (
    INSTALL_TIME_LIMIT,
    LAUNCH_CPU,
    LAUNCH_MEMORY,
    LAUNCH_SETTINGS,
    LAUNCH_TIME_LIMIT,
    check_launch_setting,
)

BOUND = {
    LAUNCH_CPU: MOST_CPU_MILLICORES,
    LAUNCH_MEMORY: MOST_MEMORY_MIB,
    LAUNCH_TIME_LIMIT: LONGEST_TIME_LIMIT_S,
    INSTALL_TIME_LIMIT: LONGEST_TIME_LIMIT_S,
}


@pytest.mark.parametrize("setting", LAUNCH_SETTINGS, ids=lambda s: s.name)
def test_rule_32_each_launch_settings_range_is_the_landlord_contracts(setting):
    assert (setting.lowest, setting.highest) == (1, BOUND[setting])
    assert setting.zero_allowed is False


@pytest.mark.parametrize("setting", LAUNCH_SETTINGS, ids=lambda s: s.name)
@pytest.mark.parametrize("end", ["lowest", "highest"])
def test_rule_32_a_value_inside_the_range_is_taken(setting, end):
    value = getattr(setting, end)
    assert check_launch_setting(setting, value) == value


@pytest.mark.parametrize("setting", LAUNCH_SETTINGS, ids=lambda s: s.name)
@pytest.mark.parametrize("value", [0, -1, 1.0, "600", True, None])
def test_rule_32_a_value_the_setting_doesnt_allow_is_refused_by_name(setting, value):
    with pytest.raises(ValueError, match=setting.name):
        check_launch_setting(setting, value)


@pytest.mark.parametrize("setting", LAUNCH_SETTINGS, ids=lambda s: s.name)
def test_rule_32_a_value_over_the_contracts_bound_is_refused_by_name(setting):
    with pytest.raises(ValueError, match=setting.name):
        check_launch_setting(setting, setting.highest + 1)


@pytest.mark.parametrize("setting", LAUNCH_SETTINGS, ids=lambda s: s.name)
@pytest.mark.parametrize("text", ["[60]", "true", '"sixty"', "{}"])
def test_rule_32_a_launch_setting_that_cant_be_read_refuses(refused, setting, text):
    (problem,) = refused(**{setting.name: text})
    assert problem.startswith(f"{setting.name}: ")
