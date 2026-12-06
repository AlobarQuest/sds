"""Rule 32, Change Manager's part: a configuration file that can't be read refuses, and a setting
only narrows what the code allows. Each refused address has a good twin that reads, so the refusal
is for the one thing that differs."""

import pytest

from sds.change_manager.settings import CHANGE_MANAGER_ADDRESS, read_change_managers_settings
from sds.instance.settings import SettingsRefusedError

ADDRESS = CHANGE_MANAGER_ADDRESS.name


def refusal_of(path):
    with pytest.raises(SettingsRefusedError) as refusal:
        read_change_managers_settings(path)
    return refusal.value


def test_rule_32_a_missing_file_refuses(tmp_path):
    refused = refusal_of(tmp_path / "not-there.toml")
    assert refused.problems == ("the configuration file is missing",)


def test_rule_32_a_path_that_isnt_a_file_refuses(tmp_path):
    refused = refusal_of(tmp_path)
    assert refused.problems == ("the configuration file isn't a file",)


def test_rule_32_a_file_that_isnt_utf8_refuses(settings_file):
    path = settings_file()
    path.write_bytes(path.read_bytes() + b'made_up = "\xff"\n')
    refused = refusal_of(path)
    assert refused.problems == ("the configuration file isn't UTF-8 text",)


@pytest.mark.parametrize(
    ("good", "bad"),
    [
        (
            "https://change-manager.example.test/signed-in/",
            "http://change-manager.example.test/signed-in/",
        ),
        (
            "https://change-manager.example.test/signed-in/",
            "https://someone@change-manager.example.test/signed-in/",
        ),
        (
            "https://change-manager.example.test/signed-in/",
            "https://change-manager.example.test:8443/signed-in/",
        ),
        (
            "https://change-manager.example.test/signed-in/",
            "https://change-manager.example.test/signed-in/#there",
        ),
    ],
)
def test_rule_32_change_managers_address_narrows_to_a_plain_https_address(settings_file, good, bad):
    read = read_change_managers_settings(settings_file(**{ADDRESS: f'"{good}"'}))
    assert read.value_of(CHANGE_MANAGER_ADDRESS) == good
    refused = refusal_of(settings_file(**{ADDRESS: f'"{bad}"'}))
    assert refused.problems == (
        f"{ADDRESS}: it's outside what the code allows: {CHANGE_MANAGER_ADDRESS.limit}",
    )
