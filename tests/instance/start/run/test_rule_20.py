"""Rule 20 for the runner's settings: an instance doesn't start without each, and a bad one is
refused by name."""

import pytest

from sds.instance.run_settings import RUN_SETTINGS


@pytest.mark.parametrize("setting", RUN_SETTINGS, ids=lambda setting: setting.name)
def test_rule_20_a_missing_run_setting_refuses_the_start_naming_it(refused, setting):
    assert refused(**{setting.name: None}) == (f"{setting.name}: it's missing",)


@pytest.mark.parametrize("setting", RUN_SETTINGS, ids=lambda setting: setting.name)
def test_rule_20_a_run_setting_of_the_wrong_type_refuses_the_start_naming_it(refused, setting):
    (problem,) = refused(**{setting.name: "[1]"})
    assert problem.startswith(f"{setting.name}: ")
