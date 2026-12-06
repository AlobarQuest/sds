"""Change Manager's settings, read and checked when it starts (rules 20 and 32).

Three are the login service's, declared once in `login_settings` and imported here: the login
service, its published keys, and the client's Change Manager as the login service names it. The
fourth is Change Manager's own address. The one login isn't one of them: the instance checks a
token's subject (rule 31), and Change Manager holds no second copy of it. No setting names a client
secret: Change Manager holds nothing but sessions.

They're read through the instance's own reader, so a missing, repeated, undeclared, unparsed, or
out-of-limit setting refuses in the same way, naming the setting and never its value.
"""

from pathlib import Path
from typing import Final

from sds.identity_and_secrets.login_settings import CHANGE_MANAGER, LOGIN_SERVICE, PUBLISHED_KEYS
from sds.instance.declarations import Declarations
from sds.instance.kinds import HttpsAddress
from sds.instance.settings import Settings, read_settings

CHANGE_MANAGER_ADDRESS: Final = HttpsAddress(
    name="change_manager_address",
    meaning=(
        "Change Manager's own address: where the login service sends the person back after they"
        " sign in."
    ),
)
CHANGE_MANAGER_SETTINGS: Final = (
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    CHANGE_MANAGER,
    CHANGE_MANAGER_ADDRESS,
)


def read_change_managers_settings(path: Path) -> Settings:
    """Every Change Manager setting in the configuration file at `path`, checked, or a
    `SettingsRefusedError` naming each bad one."""
    return read_settings(path, Declarations(CHANGE_MANAGER_SETTINGS))
