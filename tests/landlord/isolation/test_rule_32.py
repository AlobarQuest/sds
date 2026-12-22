"""Rule 32, the read-out's part: its settings only narrow. Each cap is a whole number no more than
the code's own most, and a setting that can't be read refuses the start, naming it."""

import pytest

from sds.landlord.docker import MIB
from sds.landlord.launches import DEFAULT_READ_CAPS, MOST_READ_CAPS, ReadCaps
from sds.landlord.settings import SettingError, settings_from
from tests.landlord.test_settings import GOOD


def test_rule_32_the_read_outs_caps_are_read_and_have_defaults():
    assert settings_from(GOOD).read_caps == DEFAULT_READ_CAPS
    given = {"READ_MIB": "16", "READ_ENTRIES": "300", "READ_SECONDS": "5"}
    settings = settings_from(GOOD | {f"SDS_LANDLORD_{name}": to for name, to in given.items()})
    assert settings.read_caps == ReadCaps(most_bytes=16 * MIB, most_entries=300, seconds=5)


@pytest.mark.parametrize(
    ("name", "most"),
    [
        ("SDS_LANDLORD_READ_MIB", MOST_READ_CAPS.most_bytes // MIB),
        ("SDS_LANDLORD_READ_ENTRIES", MOST_READ_CAPS.most_entries),
        ("SDS_LANDLORD_READ_SECONDS", MOST_READ_CAPS.seconds),
    ],
)
def test_rule_32_a_cap_past_the_codes_most_or_unreadable_refuses_naming_it(name, most):
    settings_from(GOOD | {name: str(most)})
    for value in (str(most + 1), "0", "many"):
        with pytest.raises(SettingError) as refused:
            settings_from(GOOD | {name: value})
        assert refused.value.settings == (name,)
