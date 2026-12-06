"""The six login settings, read together from a configuration file.

The client's four are the made-up ones the client's checker uses, and the Warden's two are the
made-up ones the Warden's checker uses. No value here is a real address, login, or token.
"""

import pytest

from sds.identity_and_secrets.login_settings import EVERY_LOGIN_SETTING
from sds.instance.declarations import Declarations
from sds.instance.settings import read_settings
from tests.identity_and_secrets.conftest import LOGIN_SETTING_LINES
from tests.identity_and_secrets.wardens_login.conftest import WARDENS_SETTING_LINES

# The six settings as a configuration file says them.
EVERY_SETTING_LINE = LOGIN_SETTING_LINES | WARDENS_SETTING_LINES


@pytest.fixture
def read_every_login_setting(tmp_path):
    """The six login settings, read from a configuration file that says `EVERY_SETTING_LINE`, with
    `changes`."""

    def read_text(**changes: str):
        lines = EVERY_SETTING_LINE | changes
        path = tmp_path / "configuration.toml"
        path.write_text("".join(f'{name} = "{value}"\n' for name, value in lines.items()))
        return read_settings(path, Declarations(EVERY_LOGIN_SETTING))

    return read_text
