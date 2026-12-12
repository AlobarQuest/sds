"""Rule 31 at Propose: the fingerprint the client approves covers each setting's name and value, and
their order."""

from dataclasses import replace

from sds.propose.proposal_version import fingerprint
from sds.propose.setting_value import SettingValue
from tests.propose.settings.conftest import FIRST, SECOND, SETTINGS, version


def test_rule_31_a_setting_s_value_changes_the_fingerprint():
    other = (replace(SETTINGS[0], value="51"), SETTINGS[1])
    assert fingerprint(version()) != fingerprint(version(settings=other))


def test_rule_31_the_settings_order_changes_the_fingerprint():
    reversed_order = (SETTINGS[1], SETTINGS[0])
    assert fingerprint(version()) != fingerprint(version(settings=reversed_order))


def test_rule_31_a_setting_with_a_value_and_one_without_have_different_fingerprints():
    assert fingerprint(version()) != fingerprint(version(settings=SETTINGS[:1]))


def test_rule_31_the_stored_content_holds_each_name_and_value_in_order():
    assert version().content()["settings"] == [
        {"name": FIRST, "value": SETTINGS[0].value},
        {"name": SECOND, "value": SETTINGS[1].value},
    ]
    assert list(SettingValue(name="A", value="b").content()) == ["name", "value"]


def test_rule_31_the_encoding_ends_with_the_settings():
    encoding = version(settings=(SettingValue(name=FIRST, value="50"),)).encoding()
    assert encoding.endswith(f',"settings":[{{"name":"{FIRST}","value":"50"}}]}}')
