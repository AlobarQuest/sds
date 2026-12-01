"""The real SDK's settings: only the two addresses, which the SDK's own defaults don't replace."""

from sds.modules.bitwarden.sdk import settings_for


def test_the_settings_hold_only_the_two_addresses():
    settings = settings_for("https://api.made-up.example", "https://identity.made-up.example")
    assert settings.to_dict() == {
        "apiUrl": "https://api.made-up.example",
        "identityUrl": "https://identity.made-up.example",
    }
