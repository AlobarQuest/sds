"""Rule 32, the Warden's login settings' part: a setting that can't be read refuses."""

import pytest

from sds.identity_and_secrets.login_settings import (
    WARDENS_LOGIN,
    WARDENS_LOGIN_SETTINGS,
    WARDENS_VIEW,
)
from sds.instance.declarations import Declarations
from sds.instance.settings import SettingsRefusedError, read_settings
from tests.identity_and_secrets.wardens_login.conftest import WARDENS_SETTING_LINES


@pytest.mark.parametrize("setting", [WARDENS_VIEW, WARDENS_LOGIN])
@pytest.mark.parametrize("written", ["42", "true", '["a-name"]'])
def test_rule_32_a_wardens_setting_that_isnt_a_name_as_text_refuses(tmp_path, setting, written):
    lines = [f'{name} = "{value}"' for name, value in WARDENS_SETTING_LINES.items()]
    lines = [
        f"{setting.name} = {written}" if line.startswith(f"{setting.name} ") else line
        for line in lines
    ]
    path = tmp_path / "configuration.toml"
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(SettingsRefusedError) as refusal:
        read_settings(path, Declarations(WARDENS_LOGIN_SETTINGS))
    (said,) = refusal.value.problems
    assert said.startswith(f"{setting.name}: ")
