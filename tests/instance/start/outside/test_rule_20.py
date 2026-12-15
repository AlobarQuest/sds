"""Rule 20 for the settings that say where the record, the secrets, and alert-hub are: an instance
doesn't start without each, and a bad one is refused by name."""

import pytest

from sds.instance.outside_settings import ALERT_HUB_HOST, OUTSIDE_SETTINGS, RECORD_PASSWORD_SECRET


@pytest.mark.parametrize("setting", OUTSIDE_SETTINGS, ids=lambda setting: setting.name)
def test_rule_20_a_missing_outside_setting_refuses_the_start_naming_it(refused, setting):
    assert refused(**{setting.name: None}) == (f"{setting.name}: it's missing",)


@pytest.mark.parametrize("host", ['"localhost"', '"Alerts.example.test"', '"a_b.example.test"'])
def test_rule_20_an_alert_hub_host_that_isnt_a_dns_name_refuses_the_start(refused, host):
    assert refused(**{ALERT_HUB_HOST.name: host}) == (
        f"{ALERT_HUB_HOST.name}: it isn't a lowercase DNS name",
    )


def test_rule_20_a_secrets_id_that_isnt_bitwardens_refuses_the_start(refused):
    (problem,) = refused(**{RECORD_PASSWORD_SECRET.name: '"not-an-id"'})
    assert problem.startswith(f"{RECORD_PASSWORD_SECRET.name}: ")
