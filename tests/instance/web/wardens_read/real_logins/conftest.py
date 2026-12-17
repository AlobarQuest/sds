"""The Warden's read with the real login token checkers, built from the instance's login settings as
`sds.instance.serving.instance_application` builds them, over the made-up login service's published
keys (`tests/identity_and_secrets/conftest.py`). The Warden's
view and login are `tests/identity_and_secrets/wardens_login/conftest.py`'s. Each token is signed by
that login service when the tests run.
"""

import pytest

from sds.identity_and_secrets.login_settings import (
    CHANGE_MANAGER,
    EVERY_LOGIN_SETTING,
    LOGIN,
    LOGIN_SERVICE,
    PUBLISHED_KEYS,
    WARDENS_LOGIN,
    WARDENS_VIEW,
    login_token_checker,
    wardens_login_token_checker,
)
from sds.instance.declarations import Declarations
from sds.instance.settings import read_settings
from tests.identity_and_secrets.conftest import (
    AUDIENCE,
    ISSUER,
    KEYS_ADDRESS,
    keys_sender,
    login_service,
    outbound,
)
from tests.identity_and_secrets.conftest import LOGIN as THE_CLIENTS_LOGIN
from tests.identity_and_secrets.wardens_login.conftest import THE_WARDENS_LOGIN, WARDENS_AUDIENCE

__all__ = ["keys_sender", "login_service", "outbound"]

SETTING_LINES = {
    LOGIN_SERVICE.name: ISSUER,
    PUBLISHED_KEYS.name: KEYS_ADDRESS,
    CHANGE_MANAGER.name: AUDIENCE,
    LOGIN.name: THE_CLIENTS_LOGIN,
    WARDENS_VIEW.name: WARDENS_AUDIENCE,
    WARDENS_LOGIN.name: THE_WARDENS_LOGIN,
}


@pytest.fixture
def login_settings(tmp_path):
    path = tmp_path / "login.toml"
    path.write_text("".join(f'{name} = "{value}"\n' for name, value in SETTING_LINES.items()))
    return read_settings(path, Declarations(EVERY_LOGIN_SETTING))


@pytest.fixture
def checker(login_settings, outbound):
    return login_token_checker(login_settings, outbound)


@pytest.fixture
def wardens_checker(login_settings, outbound):
    return wardens_login_token_checker(login_settings, outbound)


@pytest.fixture
def wardens_token(login_service):
    """The Warden's own token: the Warden's view, and the Warden's login."""
    return login_service.token(login_service.claims(aud=WARDENS_AUDIENCE, sub=THE_WARDENS_LOGIN))


@pytest.fixture
def token(login_service):
    """The client's own token: the client's Change Manager, and the client's login."""
    return login_service.token()
