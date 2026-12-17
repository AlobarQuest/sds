"""`sds-migrate-record` applies the record's migrations as its owner and lets the running role read
and add; a record it can't reach is couldn't check, a distinct exit code; and without a password it
refuses."""

import pytest
from sqlalchemy import text

from sds.instance.migrate_record import COULDNT_CHECK, FAILED, REFUSES_TO_START
from sds.instance.outside_settings import RECORD_PORT
from sds.record.migrate import VERSIONS, are_applied
from tests.instance.migrate.conftest import NOTHING_ANSWERS


def test_the_command_applies_the_migrations_and_the_running_role_reads_and_adds(
    new_database, settings_for, migrating
):
    database = new_database()
    code, logged = migrating(settings_for(database))
    assert code == 0
    assert [line["event"] for line in logged] == ["the record's migrations and grants are applied"]
    with database.engine("running").connect() as connection:
        assert are_applied(connection, (VERSIONS,)) is True
        assert connection.execute(text("SELECT count(*) FROM record.entries")).scalar() == 0


def test_a_record_that_doesnt_answer_is_couldnt_check(new_database, settings_for, migrating):
    path = settings_for(new_database(), **{RECORD_PORT.name: NOTHING_ANSWERS})
    code, [logged] = migrating(path)
    assert code == COULDNT_CHECK
    assert logged["event"] == "couldn't check: no connection to the record's database as its owner"
    assert logged["error"] == "OperationalError"


def test_a_step_that_fails_is_failed_naming_the_error_alone(
    new_database, settings_for, migrating, monkeypatch
):
    def refusing(connection, role):
        raise RuntimeError("zz-the-grant-said")

    monkeypatch.setattr("sds.instance.migrate_record.let_read_and_add", refusing)
    code, [logged] = migrating(settings_for(new_database()))
    assert code == FAILED
    assert (logged["event"], logged["error"]) == ("the migrations or grants failed", "RuntimeError")
    assert "zz-the-grant-said" not in str(logged)


@pytest.mark.parametrize("given", ["", "\n", " made-up-owner-password"])
def test_no_password_on_standard_input_refuses_to_start(
    new_database, settings_for, migrating, given
):
    code, [logged] = migrating(settings_for(new_database()), given=given)
    assert code == REFUSES_TO_START
    assert logged["event"] == "the command refuses to start: no owner's password on standard input"
