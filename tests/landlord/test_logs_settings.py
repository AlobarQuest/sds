"""The landlord's caps on logs: settings with defaults, each a whole number no more than the logs
contract allows, so a reply the landlord sends is always one the caller can read."""

import pytest

from sds.identity_and_secrets.landlord_logs import MOST_LINES, MOST_LOG_BYTES
from sds.landlord.settings import DEFAULT_LOGS_CAPS, LogsCaps, SettingError, settings_from
from tests.landlord.test_settings import GOOD


def test_the_caps_on_logs_are_read_and_have_defaults():
    assert settings_from(GOOD).logs_caps == DEFAULT_LOGS_CAPS
    given = GOOD | {"SDS_LANDLORD_LOGS_LINES": "200", "SDS_LANDLORD_LOGS_BYTES": "4096"}
    assert settings_from(given).logs_caps == LogsCaps(most_lines=200, most_bytes=4096)


def test_the_defaults_are_within_the_contract():
    assert 1 <= DEFAULT_LOGS_CAPS.most_lines <= MOST_LINES
    assert 1 <= DEFAULT_LOGS_CAPS.most_bytes <= MOST_LOG_BYTES


@pytest.mark.parametrize(
    "name, value",
    [
        ("SDS_LANDLORD_LOGS_LINES", "0"),
        ("SDS_LANDLORD_LOGS_LINES", str(MOST_LINES + 1)),
        ("SDS_LANDLORD_LOGS_LINES", "ten"),
        ("SDS_LANDLORD_LOGS_BYTES", str(MOST_LOG_BYTES + 1)),
        ("SDS_LANDLORD_LOGS_BYTES", "-5"),
        ("SDS_LANDLORD_LOGS_BYTES", "1e3"),
    ],
)
def test_a_cap_out_of_the_contracts_range_is_refused(name, value):
    with pytest.raises(SettingError) as refused:
        settings_from(GOOD | {name: value})
    assert refused.value.settings == (name,)
