"""The Warden's made-up login settings, read from a configuration file.

The login service and its keys are the made-up ones the client's checker uses: one login service.
No value here is a real address, login, or token.
"""

import pytest

from sds.identity_and_secrets.login_settings import (
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    WARDENS_LOGIN,
    WARDENS_LOGIN_SETTINGS,
    WARDENS_VIEW,
    wardens_login_token_checker,
)
from sds.instance.declarations import Declarations
from sds.instance.settings import read_settings
from tests.identity_and_secrets.conftest import ISSUER, KEYS_ADDRESS

WARDENS_AUDIENCE = "made-up-system-wide-view"
THE_WARDENS_LOGIN = "made-up-login-of-the-warden"

# The Warden's login settings as a configuration file says them.
WARDENS_SETTING_LINES = {
    LOGIN_SERVICE.name: ISSUER,
    PUBLISHED_KEYS.name: KEYS_ADDRESS,
    WARDENS_VIEW.name: WARDENS_AUDIENCE,
    WARDENS_LOGIN.name: THE_WARDENS_LOGIN,
}


@pytest.fixture
def read_wardens_settings(tmp_path):
    """The Warden's login settings, read from a configuration file that says
    `WARDENS_SETTING_LINES`, with `changes`; a change of `None` leaves its line out."""

    def read_text(**changes: str | None):
        lines = {
            name: value
            for name, value in (WARDENS_SETTING_LINES | changes).items()
            if value is not None
        }
        path = tmp_path / "configuration.toml"
        path.write_text("".join(f'{name} = "{value}"\n' for name, value in lines.items()))
        return read_settings(path, Declarations(WARDENS_LOGIN_SETTINGS))

    return read_text


@pytest.fixture
def wardens_checker(read_wardens_settings, outbound):
    return wardens_login_token_checker(read_wardens_settings(), outbound)


@pytest.fixture
def wardens_token(login_service):
    return login_service.token(login_service.claims(aud=WARDENS_AUDIENCE, sub=THE_WARDENS_LOGIN))
