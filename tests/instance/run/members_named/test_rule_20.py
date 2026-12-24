"""Rule 20, the settings that name members, and Bitwarden's servers: the instance refuses to start
on one that names an app the record doesn't know, naming the setting and the app, or on a server's
address its store can't use, naming the setting. A record whose members can't be read is couldn't
check. Nothing is served, so no lane runs."""

import pytest
from sqlalchemy import text

from sds.instance.members_named import NAME_MEMBERS
from sds.instance.run import COULDNT_CHECK, REFUSES_TO_START, Start, main
from sds.intake.exposure_settings import EXPOSURE_RAISED_AGAIN_EVERY_FOR
from sds.modules.bitwarden.settings import API_SERVER, IDENTITY_SERVER
from sds.record.member_entries import MemberName
from sds.record.samples import onboarding_proposed
from tests.instance.run.test_serving import starting
from tests.record.conftest import new_database, server

__all__ = ["new_database", "server"]

REFUSED = "the instance refuses to start on its settings"
UNCHECKED = "the instance couldn't check its record, so it doesn't start"


def naming(setting, *members):
    """The setting as the file says it, for each of `members`."""
    if setting is EXPOSURE_RAISED_AGAIN_EVERY_FOR:
        return "{" + ", ".join(f"{member} = 3600" for member in members) + "}"
    return "[" + ", ".join(f'"{member}"' for member in members) + "]"


@pytest.fixture
def start_with(tmp_path, values, new_database, capsys):
    """Starts an instance whose settings are `values` with `changes`, on a record that holds an
    entry about `member-a`."""
    database = new_database().in_service()
    client = values["client_name"].strip('"')
    database.member_record().add(onboarding_proposed(MemberName(client, "member-a")))
    database.member_record().add(onboarding_proposed(MemberName("another", "member-z")))

    def start(**changes):
        return starting(tmp_path, values | changes, database, capsys)()

    start.database = database
    return start


@pytest.mark.parametrize("setting", NAME_MEMBERS, ids=lambda setting: setting.name)
def test_rule_20_a_setting_that_names_an_unknown_app_refuses_the_start(start_with, setting):
    code, handed, [logged] = start_with(**{setting.name: naming(setting, "member-a", "member-z")})
    assert (code, handed, logged["event"]) == (REFUSES_TO_START, [], REFUSED)
    assert logged["problems"] == [
        f"{setting.name}: it names member-z, an app the record doesn't know"
    ]


def test_rule_20_every_such_setting_is_named_at_once(start_with):
    changes = {setting.name: naming(setting, "nobody") for setting in NAME_MEMBERS}
    code, _, [logged] = start_with(**changes)
    assert code == REFUSES_TO_START
    assert [each.split(":")[0] for each in logged["problems"]] == list(changes)


def test_rule_20_settings_that_name_a_known_app_start(start_with):
    changes = {setting.name: naming(setting, "member-a") for setting in NAME_MEMBERS}
    code, handed, _ = start_with(**changes)
    assert (code, len(handed)) == (0, 1)


def test_rule_20_no_members_and_no_such_settings_start(tmp_path, values, new_database, capsys):
    none = {setting.name: naming(setting) for setting in NAME_MEMBERS}
    database = new_database().in_service()
    code, handed, _ = starting(tmp_path, values | none, database, capsys)()
    assert (code, len(handed)) == (0, 1)


def test_rule_20_members_that_cant_be_read_are_couldnt_check(start_with, server):
    with start_with.database.engine("owner").begin() as connection:
        connection.execute(text(f"REVOKE SELECT ON record.member_entries FROM {server.running}"))
    [setting, *_] = NAME_MEMBERS
    code, handed, [logged] = start_with(**{setting.name: naming(setting, "member-a")})
    assert (code, handed, logged["event"]) == (COULDNT_CHECK, [], UNCHECKED)
    assert logged["why"] == "the record's members couldn't be read: ProgrammingError"


@pytest.mark.parametrize("setting", [API_SERVER, IDENTITY_SERVER], ids=lambda each: each.name)
def test_rule_20_a_bitwarden_address_its_store_cant_use_refuses_by_the_settings_name(
    settings_file, setting, tmp_path, capsys
):
    commit = tmp_path / "commit"
    commit.write_text("c3" * 20 + "\n")
    lines = [
        f'{setting.name} = "https://made_up.example.test"'
        if line.startswith(f"{setting.name} =")
        else line
        for line in settings_file.read_text().splitlines()
    ]
    settings_file.write_text("\n".join(lines) + "\n")
    assert main(["--settings", str(settings_file)], start=Start(commit_file=commit)) == 2
    printed = capsys.readouterr().out
    assert f"{setting.name}: it isn't https:// with a host name" in printed
    assert "made_up" not in printed
