"""What the takeover's own statements do on a real PostgreSQL: the source's other databases are
seen, and each role the source has is made where it's missing, whatever its name."""

import json

from sds.landlord.proof_commands import others_command, prepare_command, preparing
from tests.landlord.take_over.conftest import DATABASE


def test_the_servers_other_databases_are_seen_and_the_default_one_isnt(taking):
    code, output, _ = taking.docker._local(others_command(30), b"")
    named = json.loads(output)
    assert code == 0
    assert "postgres" in named
    assert taking.docker.settings["POSTGRES_DB"] not in named
    assert "template1" not in named


def test_what_the_servers_own_database_holds_is_never_passed_over(taking):
    looked = []
    taking.docker.before = lambda command: looked.append(command)
    taking.run()
    assert [each for each in looked if each[4:5] == ("postgres",) and "held" in each[-1]]


def test_a_role_is_made_whatever_its_name_and_can_sign_in_to_nothing(taking):
    database, role = f"{taking.server.prefix}_made", f"{taking.server.prefix} o'dd \"role"
    taking.server.databases.append(database)
    given = preparing(database, [role, taking.server.owner])
    code, _, errors = taking.docker._local(prepare_command(30), given)
    try:
        assert (code, errors) == (0, b"")
        found = taking.on("postgres", "SELECT rolname, rolcanlogin FROM pg_roles")
        assert (role, False) in [tuple(each) for each in found]
    finally:
        quoted = role.replace('"', '""')
        taking.server.run(f'DROP ROLE IF EXISTS "{quoted}"')
    assert DATABASE in taking.docker.standing
