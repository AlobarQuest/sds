"""Rule 18 for the sets: a setting is set only through the secret store module, whose landlord
caller holds the hosting credential, never by the instance or another module."""

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.release.deploy import READ
from tests.release.after_the_merge.sets.conftest import VALUE_MARK, Setting


def test_rule_18_every_call_that_holds_a_value_goes_to_the_secret_store_module():
    setting = Setting()
    setting.steps_to(READ)
    holding = [called.call for called in setting.calls() if VALUE_MARK in called.call.ask]
    assert len(holding) == 2
    assert {call.module for call in holding} == {SECRET_STORE}


def test_rule_18_no_other_modules_station_is_asked_a_set():
    setting = Setting()
    setting.steps_to(READ)
    others = [*setting.flow.module.placed, *setting.app.placed, *setting.health.placed]
    assert all(VALUE_MARK not in placed.call.ask for placed in others)
