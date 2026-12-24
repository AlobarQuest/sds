"""The record's rights check, on every run of the kit: the running role may only read and add. A
run whose record is migrated already asks for it alone, which changes nothing."""

import json
import subprocess
import sys

import pytest
from kit import A_PERSONS_STEP, check
from kit_record import RIGHTS
from kit_server import Ran
from sqlalchemy import text

from sds.instance.outside_settings import RECORD_PORT
from tests.instance.migrate.conftest import NOTHING_ANSWERS, OWNER_PASSWORD, settings_for
from tests.instance.start.conftest import values
from tests.landlord.server_kit.conftest import SECRETS
from tests.record.conftest import new_database, server

__all__ = ["new_database", "server", "settings_for", "values"]

MIGRATIONS = "record's migrations"
RIGHT = "UPDATE on the table record.entries"


def asked(world):
    """What was given to each rights check, by the commands run."""
    return [given for command, given in world.server.commands if RIGHTS in command]


def test_a_run_after_one_that_found_a_right_beyond_finds_it_again(world):
    world.server.rights_beyond = [RIGHT]
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (1, MIGRATIONS)
    assert world.server.migrated

    code, lines, changes = world.run()
    assert (code, lines[-1]["at"], changes) == (1, MIGRATIONS, [])
    assert RIGHT in lines[-2]["reason"]

    world.server.rights_beyond = []
    code, lines, _ = world.run()
    assert code == 0
    assert lines[-1]["run"] == "done"


def test_a_run_with_nothing_to_change_asks_for_the_check_and_changes_nothing(world):
    world.run()
    assert asked(world) == []  # the command that migrates makes the check itself
    code, _, changes = world.run()
    assert (code, changes) == (0, [])
    assert asked(world) == [SECRETS["record_owner_password"]]
    assert world.server.changes.count("migrate") == 0


@pytest.mark.parametrize(
    "ran",
    [
        Ran(3, ""),
        Ran(0, ""),
        Ran(0, "not json"),
        Ran(0, '{"rights": "none"}'),
        Ran(0, '{"rights": [1], "one_ahead": false}'),
        Ran(0, '{"rights": []}'),
    ],
    ids=str,
)
def test_rights_that_cant_be_read_are_couldnt_check(world, monkeypatch, ran):
    world.run()
    monkeypatch.setattr(world.server, "_rights", lambda: ran)
    code, lines, changes = world.run()
    assert (code, lines[-1]["at"], changes) == (3, MIGRATIONS, [])


def test_a_check_that_cant_answer_says_why(world, monkeypatch):
    world.run()
    ran = Ran(3, '{"event": "the rights can\'t be read", "error": "OperationalError"}\n')
    monkeypatch.setattr(world.server, "_rights", lambda: ran)
    code, lines, _ = world.run()
    reason = "the rights check exited 3: the rights can't be read, OperationalError"
    assert (code, lines[-2]["reason"]) == (3, reason)


def test_on_a_record_one_release_ahead_a_right_found_is_left_for_a_person_to_judge(world):
    """On the way back the last release's code doesn't know what the newer one gave the role."""
    world.run()
    world.server.one_ahead = True
    assert "rights" not in world.run()[1][-1].get("person", "")
    world.server.rights_beyond = [RIGHT]
    code, lines, _ = world.run()
    assert (code, lines[-1]["run"]) == (0, "done")
    assert RIGHT in lines[-1]["person"]


def test_the_check_that_only_looks_doesnt_ask_for_it(world):
    world.run()
    world.server.commands.clear()
    world.server.changes.clear()
    assert check(world.fresh()) != A_PERSONS_STEP
    assert (asked(world), world.server.changes) == ([], [])


def the_script(path, password=OWNER_PASSWORD):
    return subprocess.run(
        [sys.executable, "-c", RIGHTS, "--settings", str(path)],
        input=password,
        capture_output=True,
        text=True,
    )


def put(database, statement):
    with database.engine("owner").begin() as connection:
        connection.execute(text(statement))


def test_the_script_names_each_right_beyond_and_takes_none_away(new_database, settings_for):
    database = new_database().in_service()
    path = settings_for(database)
    ran = the_script(path)
    assert (ran.returncode, json.loads(ran.stdout)) == (0, {"rights": [], "one_ahead": False})
    put(database, f"GRANT UPDATE ON record.entries TO {database.server.running}")
    for _ in range(2):
        ran = the_script(path)
        assert json.loads(ran.stdout) == {"rights": [RIGHT], "one_ahead": False}
    assert OWNER_PASSWORD not in ran.stdout + ran.stderr


def test_the_script_says_that_the_record_is_one_release_ahead(new_database, settings_for):
    database = new_database().in_service()
    put(database, "UPDATE public.alembic_version SET version_num = '0003_next'")
    ran = the_script(settings_for(database))
    assert json.loads(ran.stdout) == {"rights": [], "one_ahead": True}


def test_the_script_exits_3_on_a_record_that_doesnt_answer_and_2_on_no_password(
    new_database, settings_for
):
    path = settings_for(new_database(), **{RECORD_PORT.name: NOTHING_ANSWERS})
    ran = the_script(path)
    assert ran.returncode == 3
    assert "Traceback" not in ran.stderr
    assert json.loads(ran.stdout)["error"] == "OperationalError"
    assert the_script(path, password="").returncode == 2
