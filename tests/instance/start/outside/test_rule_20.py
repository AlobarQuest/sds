"""Rule 20 for the settings that say where the record, the secrets, alert-hub, and the landlord
are: an instance doesn't start without each, and a bad one is refused by name."""

import pytest

from sds.instance.outside_settings import (
    ALERT_HUB_HOST,
    CHANGE_MANAGER_CONTAINER,
    CHANGE_MANAGER_HOST,
    LANDLORD_HOST,
    OUTSIDE_SETTINGS,
    RECORD_PASSWORD_SECRET,
)


@pytest.mark.parametrize("setting", OUTSIDE_SETTINGS, ids=lambda setting: setting.name)
def test_rule_20_a_missing_outside_setting_refuses_the_start_naming_it(refused, setting):
    assert refused(**{setting.name: None}) == (f"{setting.name}: it's missing",)


@pytest.mark.parametrize(
    "host", ['"landlord.example.test"', '"https://landlord-a1"', '"landlord-a1:8080"', '"10.0.0.1"']
)
def test_rule_20_a_landlords_host_that_isnt_a_containers_name_refuses_the_start(refused, host):
    [problem] = refused(**{LANDLORD_HOST.name: host})
    assert problem.startswith(f"{LANDLORD_HOST.name}: it's outside what the code allows: ")


@pytest.mark.parametrize("setting", [ALERT_HUB_HOST, CHANGE_MANAGER_HOST], ids=lambda s: s.name)
@pytest.mark.parametrize("host", ['"localhost"', '"Alerts.example.test"', '"a_b.example.test"'])
def test_rule_20_a_host_that_isnt_a_dns_name_refuses_the_start(refused, setting, host):
    assert refused(**{setting.name: host}) == (f"{setting.name}: it isn't a lowercase DNS name",)


def test_rule_20_a_secrets_id_that_isnt_bitwardens_refuses_the_start(refused):
    (problem,) = refused(**{RECORD_PASSWORD_SECRET.name: '"not-an-id"'})
    assert problem.startswith(f"{RECORD_PASSWORD_SECRET.name}: ")


@pytest.mark.parametrize("container", ['"Change-Manager"', '"change_manager"', '"-change-manager"'])
def test_rule_20_a_container_the_landlord_wouldnt_name_refuses_the_start(refused, container):
    assert refused(**{CHANGE_MANAGER_CONTAINER.name: container}) == (
        f"{CHANGE_MANAGER_CONTAINER.name}: it isn't a name the landlord gives a container",
    )
