"""The migrate ask runs only on the database it names: before anything is fetched or built, the
database's address in the app's own settings is compared with the one on the client's list, as the
hosting reports it. Another database is refused by name. Settings that don't say which one, and a
read that fails, are couldn't check, never a pass. No setting's value reaches a log line or a
reply."""

import json

import pytest

from sds.landlord.vendors import AppSettings
from tests.landlord.migrate.conftest import ASK_ID, VALUE_MARK, address, done, migrate_body

WRONG = (403, {"refused": "wrong_database"})


def nothing_ran(migrating):
    assert migrating.code.asked == []
    assert migrating.docker.builds == [] and migrating.docker.created_runs == []
    assert migrating.docker.created == [], "no network was probed"
    assert migrating.journal.read_migration("client-a", ASK_ID) is None


def with_settings(migrating, **values):
    migrating.hosting.settings["appuuida1"] = AppSettings(values)


@pytest.mark.parametrize(
    "given",
    [
        address("dbuuida1"),
        address("dbuuida1", scheme="postgresql"),
        address("DBUUIDA1", rest="/app?sslmode=require&schema=public"),
        address("dbuuida1", scheme="postgresql+made-up"),
        "postgres://dbuuida1",
    ],
    ids=["postgres", "postgresql", "with options", "with a driver", "the host alone"],
)
def test_settings_that_name_the_asked_database_run(migrating, given):
    with_settings(migrating, DATABASE_URL=given, DIRECT_URL=address("dbuuida1"))
    assert migrating.ask(migrate_body()) == (200, done())


def test_postgresqls_own_host_setting_names_the_database_too(migrating):
    with_settings(migrating, PGHOST="dbuuida1", PGUSER="made-up")
    assert migrating.ask(migrate_body()) == (200, done())


def test_postgresqls_own_host_setting_at_another_database_is_refused(migrating):
    with_settings(migrating, PGHOST="dbuuidb1")
    assert migrating.ask(migrate_body()) == WRONG
    nothing_ran(migrating)


@pytest.mark.parametrize("host", ["dbuuidb1", "dbuuida1.example.test", "10.0.0.9"])
def test_settings_that_name_another_database_are_refused_and_nothing_runs(migrating, host, capfd):
    with_settings(migrating, DATABASE_URL=address(host))
    assert migrating.ask(migrate_body()) == WRONG
    nothing_ran(migrating)
    written = capfd.readouterr().out
    assert VALUE_MARK not in written and host not in written


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"THEME": "dark"},
        {"DATABASE_URL": ""},
        {"DATABASE_URL": address("")},
        {"DATABASE_URL": address("dbuuida1,dbuuidb1")},
        {"DATABASE_URL": f"'{address('dbuuida1')}'"},
        {"DATABASE_URL": address("dbuuida1", rest="/app?host=dbuuidb1")},
        {"DATABASE_URL": address("dbuuida1", rest="/app?%68ost=dbuuidb1")},
        {"DATABASE_URL": address("dbuuida1", rest="/app?hostaddr=10.0.0.9")},
        {"DATABASE_URL": f"postgres://role:12/{VALUE_MARK}@dbuuida1:5432/app"},
        {"DATABASE_URL": f"postgres://role:12?{VALUE_MARK}@dbuuida1:5432/app"},
        {"DATABASE_URL": f"postgres://role:12#{VALUE_MARK}@dbuuida1:5432/app"},
        {"DATABASE_URL": address("[::1")},
        {"DATABASE_URL": address("dbuuida1"), "DIRECT_URL": address("dbuuidb1")},
        {"DATABASE_URL": address("dbuuidb1"), "DIRECT_URL": f"'{address('dbuuida1')}'"},
        {"DATABASE_URL": address("dbuuida1"), "PGHOST": "dbuuidb1"},
        {"DATABASE_URL": address("dbuuida1"), "PGHOST": "dbuuida1,dbuuidb1"},
        {"DATABASE_URL": address("dbuuida1"), "PGHOSTADDR": "10.0.0.9"},
        {"DATABASE_URL": address("dbuuida1"), "PGSERVICE": "made-up"},
        {"DATABASE_URL": address("dbuuida1"), "OTHER": address("dbuuidb1", "postgresql+x")},
    ],
    ids=[
        "no settings",
        "no address",
        "an empty one",
        "no host",
        "two hosts",
        "quoted",
        "a host among its options",
        "one spelled otherwise",
        "a host's address among its options",
        "a slash in its password",
        "a question mark in its password",
        "a hash in its password",
        "a broken host",
        "two databases",
        "one of two unreadable",
        "another host in PGHOST",
        "two hosts in PGHOST",
        "a host's address in PGHOSTADDR",
        "a service in PGSERVICE",
        "another by a driver's address",
    ],
)
def test_settings_that_dont_say_which_database_couldnt_check_and_nothing_runs(
    migrating, values, capfd
):
    with_settings(migrating, **values)
    assert migrating.ask(migrate_body()) == (503, None)
    nothing_ran(migrating)
    assert VALUE_MARK not in capfd.readouterr().out


@pytest.mark.parametrize("failing", ["settings_failing", "host_failing"])
def test_a_read_of_the_hosting_that_fails_couldnt_check_and_nothing_runs(migrating, failing):
    setattr(migrating.hosting, failing, True)
    assert migrating.ask(migrate_body())[0] == 503
    nothing_ran(migrating)


def test_a_host_reported_that_isnt_the_listed_databases_couldnt_check(migrating):
    """Even when the app's settings name that host: the list and the hosting don't agree."""
    migrating.hosting.database_hosts["dbuuida1"] = "dbuuidb1"
    with_settings(migrating, DATABASE_URL=address("dbuuidb1"))
    assert migrating.ask(migrate_body())[0] == 503
    nothing_ran(migrating)


def test_the_run_gets_the_settings_that_were_compared(migrating):
    """The settings are read once, so none can change between the check and the run."""
    migrating.ask(migrate_body())
    assert migrating.hosting.asked_settings == ["appuuida1"]
    [(_, new)] = migrating.docker.created_runs
    assert new.environment is migrating.hosting.settings["appuuida1"]


def test_the_refusal_names_only_the_refusal(migrating):
    with_settings(migrating, DATABASE_URL=address("dbuuidb1"))
    status, raw = migrating.running.ask("/v1/migrate", migrate_body())
    assert (status, json.loads(raw)) == WRONG
