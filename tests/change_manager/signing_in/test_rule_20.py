"""Rule 20, the login service's end-session address: it may be left out, and a bad one refuses the
start and is named, with no value repeated."""

import json

import pytest

from sds.change_manager.run import main
from sds.change_manager.settings import read_change_managers_settings
from sds.change_manager.sign_in_parts import sign_in_parts, wardens_sign_in_parts
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.settings import SettingsRefusedError
from tests.change_manager.conftest import never_found
from tests.identity_and_secrets.conftest import LOGIN_HOST

NAME = "login_service_end_session"
GOOD = f"https://{LOGIN_HOST}/application/o/made-up/end-session/"


def parts_from(path, builds=sign_in_parts):
    settings = read_change_managers_settings(path)
    return builds(settings, Outbound(never_found, sleep=lambda _: None))


@pytest.mark.parametrize("builds", [sign_in_parts, wardens_sign_in_parts])
def test_rule_20_the_end_session_address_may_be_left_out(settings_file, builds):
    assert parts_from(settings_file(), builds).end_session_address is None
    given = parts_from(settings_file(**{NAME: f'"{GOOD}"'}), builds)
    assert given.end_session_address == GOOD


@pytest.mark.parametrize(
    "bad",
    [
        '""',
        "42",
        f'"http://{LOGIN_HOST}/zz-marked/"',
        f'"https://{LOGIN_HOST}/zz-marked/?id_token_hint=a"',
        '"https://zz-marked.example.test/end-session/"',
        f'"https://{LOGIN_HOST}"',
        f'"https://{LOGIN_HOST}/zz-marked/../end-session/"',
    ],
)
def test_rule_20_a_bad_end_session_address_refuses_and_is_named(settings_file, bad):
    with pytest.raises(SettingsRefusedError) as refusal:
        parts_from(settings_file(**{NAME: bad}))
    [said] = refusal.value.problems
    assert said.startswith(f"{NAME}: ")
    assert "zz-marked" not in said


def test_rule_20_change_manager_doesnt_start_on_a_bad_end_session_address(
    settings_file, commit_file, capsys
):
    path = settings_file(**{NAME: '"https://zz-marked.example.test/end-session/"'})
    served = []
    assert main(["--settings", str(path)], commit_file=commit_file, serve=served.append) == 2
    [line] = capsys.readouterr().out.splitlines()
    assert NAME in str(json.loads(line)["problems"])
    assert "zz-marked" not in line
    assert served == []
