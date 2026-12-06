"""The Bitwarden adapter's five settings, read from a configuration file.

Every ID is made when a test runs, and the addresses are made up. Nothing here is real.
"""

import uuid

import pytest

from sds.instance.declarations import Declarations
from sds.instance.settings import read_settings
from sds.modules.bitwarden.settings import BITWARDEN_SETTINGS


def setting_lines() -> dict[str, str]:
    """The five settings as a configuration file says them, with new IDs each time."""
    return {
        "bitwarden_organization": str(uuid.uuid4()),
        "bitwarden_sds_project": str(uuid.uuid4()),
        "bitwarden_client_project": str(uuid.uuid4()),
        "bitwarden_api_server": "https://api.made-up.example",
        "bitwarden_identity_server": "https://identity.made-up.example",
    }


@pytest.fixture
def lines():
    return setting_lines()


@pytest.fixture
def read_bitwarden_settings(tmp_path, lines):
    """The five settings, read from a configuration file that says `lines`, with `changes`."""

    def read_text(**changes: str):
        path = tmp_path / "configuration.toml"
        said = lines | changes
        path.write_text("".join(f'{name} = "{value}"\n' for name, value in said.items()))
        return read_settings(path, Declarations(BITWARDEN_SETTINGS))

    return read_text
