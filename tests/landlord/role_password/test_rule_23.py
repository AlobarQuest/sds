"""Rule 23, for a role's password: what the landlord is given reaches the database on standard input
alone. No command line, log line, or reply holds it, whether the change worked or not."""

import pytest

from tests.landlord.role_password.conftest import VERIFIER


@pytest.mark.parametrize("exits", [0, 1])
def test_rule_23_the_verifier_is_on_standard_input_alone(database, capfd, exits):
    # What a database might say of a statement that failed: the statement.
    database.exits, database.says = exits, f"ERROR near {VERIFIER}".encode()
    status, reply = database.ask()
    assert status == (503 if exits else 200)
    [given] = database.docker.given
    assert VERIFIER.encode() in given
    [(_, command)] = database.docker.executed
    logged = capfd.readouterr()
    for each in (*command, reply.decode(), logged.out, logged.err):
        assert VERIFIER not in each


def test_rule_23_the_database_is_told_to_log_no_statement_before_the_change(database):
    database.ask()
    [given] = database.docker.given
    before = given.decode().partition("ALTER ROLE")[0]
    assert "log_statement = 'none'" in before
    assert "log_min_error_statement = 'panic'" in before
    assert "log_min_duration_statement = -1" in before
