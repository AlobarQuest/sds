"""Rule 23, the migrations command's part: the owner's password comes on standard input, never on
the command line or in the environment, and goes only into the connection's parameters: never into
the database's address or a log line."""

import pytest

from sds.instance import as_the_owner, check_record_copy, migrate_record, outside
from tests.instance.migrate.conftest import OWNER_PASSWORD


@pytest.mark.parametrize("command", [migrate_record, check_record_copy])
def test_rule_23_the_command_takes_no_password_on_its_command_line(tmp_path, command):
    with pytest.raises(SystemExit) as refused:
        command.main(["--settings", str(tmp_path / "s.toml"), "--password", "x"])
    assert refused.value.code == 2


def test_rule_23_the_password_goes_into_the_connection_alone(
    new_database, settings_for, migrating, monkeypatch
):
    opened = []
    real = outside.open_engine

    def keeping(address, **limits):
        opened.append(address)
        return real(address, **limits)

    monkeypatch.setattr(outside, "open_engine", keeping)
    code, logged = migrating(settings_for(new_database()))
    assert code == 0
    [address] = opened
    assert OWNER_PASSWORD not in address
    assert OWNER_PASSWORD not in str(logged)


def test_rule_23_the_password_on_standard_input_reaches_the_connection(
    new_database, settings_for, migrating, monkeypatch
):
    given = []
    real = as_the_owner.put_password

    def keeping(password, parameters):
        real(password, parameters)
        given.append(parameters["password"])

    monkeypatch.setattr(as_the_owner, "put_password", keeping)
    assert migrating(settings_for(new_database()))[0] == 0
    assert set(given) == {OWNER_PASSWORD}


def test_rule_23_the_check_on_a_copy_puts_the_password_into_its_connections_alone(
    in_service, settings_for, checking, next_migration, monkeypatch
):
    """The record's connection, the copy's, and the one the copy is made from."""
    opened = []
    real = outside.open_engine

    def keeping(address, **limits):
        opened.append(address)
        return real(address, **limits)

    monkeypatch.setattr(outside, "open_engine", keeping)
    path = settings_for(in_service)
    code, logged = checking(path, versions=next_migration("SELECT 1"))
    assert code == 0
    assert len(opened) == 3
    assert OWNER_PASSWORD not in str(opened) + str(logged)
