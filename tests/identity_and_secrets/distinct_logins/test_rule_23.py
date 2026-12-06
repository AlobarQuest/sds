"""Rule 23, the check that the logins differ: a refusal names the settings, never their values."""

import uuid

import pytest

from sds.identity_and_secrets.login_settings import check_the_logins_differ
from sds.instance.settings import SettingsRefusedError


def test_rule_23_a_refusal_holds_no_value(read_every_login_setting):
    view = f"made-up-view-{uuid.uuid4().hex}"
    login = f"made-up-login-{uuid.uuid4().hex}"
    settings = read_every_login_setting(
        change_manager=view, wardens_view=view, login=login, wardens_login=login
    )
    with pytest.raises(SettingsRefusedError) as refusal:
        check_the_logins_differ(settings)
    said = [str(refusal.value), *refusal.value.problems]
    assert len(said) == 3
    for value in (view, login):
        assert all(value not in text for text in said)
