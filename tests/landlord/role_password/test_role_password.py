"""What can't be shown changed is couldn't check, with its reason logged, and a password changed on
a real PostgreSQL opens it."""

import os
import shutil

import pytest

from sds.identity_and_secrets.scram import verifier_for
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.role_password import NO_ROLE
from tests.landlord.conftest import log_lines, record_table
from tests.landlord.restore.conftest import TOOLS, LocalPostgres
from tests.landlord.role_password.conftest import CONTAINER
from tests.record.conftest import Server, opens, passwords_are_asked_of, read_test_address


def _reason(capfd):
    return [line["reason"] for line in log_lines(capfd.readouterr()) if "reason" in line]


def test_a_list_that_gives_no_role_is_couldnt_check(database, capfd):
    database.list(record_table().replace('role = "sds_running"\n', ""))
    assert database.ask()[0] == 503
    assert database.docker.executed == []
    assert _reason(capfd) == [NO_ROLE]


def test_a_docker_that_fails_is_couldnt_check(database):
    database.docker.failing.add("execute_from")
    assert database.ask()[0] == 503


def test_a_database_that_refuses_is_couldnt_check_in_fixed_words(database, capfd):
    database.exits, database.says = 3, b"zz-marker"
    assert database.ask()[0] == 503
    assert _reason(capfd) == ["psql exited 3"]


@pytest.fixture
def server():
    missing = [tool for tool in TOOLS if shutil.which(tool) is None]
    if missing:
        pytest.skip(f"couldn't check: {', '.join(missing)} isn't on this machine")
    server = Server(read_test_address(os.environ))
    try:
        server.make_roles()
        passwords_are_asked_of(server, server.running)
        yield server
    finally:
        server.drop_everything()


def test_a_real_roles_password_is_changed_and_asking_again_does_no_harm(server, database):
    record = server.make_database()
    real = LocalPostgres(server.url)
    database.docker.execute_from = real.execute_from
    database.list(record_table(role=server.running, database=record.name))
    old, new = SecretValue("made-up-old-" + "1" * 20), SecretValue("made-up-new-" + "2" * 20)

    assert database.ask(verifier=verifier_for(old).reveal())[0] == 200
    assert opens(record, old.reveal())
    for _ in range(2):
        assert database.ask(verifier=verifier_for(new).reveal())[0] == 200
        assert opens(record, new.reveal())
        assert not opens(record, old.reveal())
    assert set(real.ran_in) == {CONTAINER}
