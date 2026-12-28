"""Change Manager's settings, read and checked when it starts (rules 20 and 32).

Four are the login service's, declared once in `login_settings` and imported here: the login
service, its published keys, the client's Change Manager as the login service names it, and the
Warden's view, the audience of the Warden's sign-in (D-128). The fifth is Change Manager's own
address, where the login service sends the client's person back. The sixth and seventh are the login
service's addresses for a sign-in: where the browser is sent to sign in, and where the one-use code
it gives back is exchanged for the person's signed login token. Whether those two are on the login
service's host, with a plain path, is for the sign-in's parts to say when they're built from these
settings (`sds.change_manager.sign_in_parts`). The eighth is the client's instance, which Change
Manager calls by its container's name on the client's instance network, since the instance has no
public address (D-155). The ninth may be left out: the login service's address that ends its own
session, where signing out sends the browser. Neither login is one of them: the instance checks a
token's subject (rule 31), and Change Manager holds no second copy of it. No setting names a client
secret: Change Manager holds nothing but sessions.

They're read through the instance's own reader, so a missing, repeated, undeclared, unparsed, or
out-of-limit setting refuses in the same way, naming the setting and never its value.
"""

from pathlib import Path
from typing import Final

from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    WARDENS_VIEW,
)
from sds.instance.declarations import Declarations
from sds.instance.kinds import HttpsAddress, PrivateName
from sds.instance.settings import Settings, read_settings

CHANGE_MANAGER_ADDRESS: Final = HttpsAddress(
    name="change_manager_address",
    meaning=(
        "Change Manager's own address: where the login service sends the person back after they"
        " sign in."
    ),
)
LOGIN_SERVICE_AUTHORIZATION: Final = HttpsAddress(
    name="login_service_authorization",
    meaning="Where the login service signs a person in: Change Manager sends the browser there.",
)
LOGIN_SERVICE_TOKEN: Final = HttpsAddress(
    name="login_service_token",
    meaning=(
        "Where the login service exchanges the one-use code it gives back for the person's signed"
        " login token."
    ),
)
LOGIN_SERVICE_END_SESSION: Final = HttpsAddress(
    name="login_service_end_session",
    meaning=(
        "Where the login service ends a person's session: signing out of Change Manager sends the"
        " browser there. Left out, signing out ends Change Manager's session alone, and says so."
    ),
    optional=True,
)
INSTANCE_ADDRESS: Final = PrivateName(
    name="instance_address",
    meaning=(
        "The container's name of the client's instance, on the network Change Manager shares with"
        " it: Change Manager reads the record and adds the client's answers there."
    ),
)
CHANGE_MANAGER_SETTINGS: Final = (
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    CHANGE_MANAGER,
    WARDENS_VIEW,
    CHANGE_MANAGER_ADDRESS,
    LOGIN_SERVICE_AUTHORIZATION,
    LOGIN_SERVICE_TOKEN,
    INSTANCE_ADDRESS,
    LOGIN_SERVICE_END_SESSION,
)


def read_change_managers_settings(path: Path) -> Settings:
    """Every Change Manager setting in the configuration file at `path`, checked, or a
    `SettingsRefusedError` naming each bad one."""
    return read_settings(path, Declarations(CHANGE_MANAGER_SETTINGS))
