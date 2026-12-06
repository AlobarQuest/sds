"""Rule 7, the login settings' part: one login can't be both the client and the Warden.

The client's checker and the Warden's compare a token's `aud` and `sub` with their own settings, so
equal settings would let the Warden's token through the client's paths. Equal settings refuse.
"""

import pytest

from sds.identity_and_secrets.login_settings import check_the_logins_differ
from sds.instance.settings import SettingsRefusedError
from tests.identity_and_secrets.conftest import AUDIENCE
from tests.identity_and_secrets.conftest import LOGIN as THE_CLIENTS_LOGIN


@pytest.mark.parametrize(
    "changes",
    [
        {"wardens_view": AUDIENCE},
        {"wardens_login": THE_CLIENTS_LOGIN},
        {"wardens_view": AUDIENCE, "wardens_login": THE_CLIENTS_LOGIN},
    ],
)
def test_rule_7_the_wardens_login_settings_cant_be_the_clients(read_every_login_setting, changes):
    with pytest.raises(SettingsRefusedError) as refusal:
        check_the_logins_differ(read_every_login_setting(**changes))
    assert len(refusal.value.problems) == len(changes)
    for name in changes:
        assert any(problem.startswith(f"{name}: ") for problem in refusal.value.problems)
