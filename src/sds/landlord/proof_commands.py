"""The commands a takeover runs in a Postgres container, beside the dump's and the restore's
(`postgres_commands`, whose way of running each this shares): what it reads of the source, and how
it makes the throwaway database ready.

Everything asked of the source is a read, in sessions that refuse a write.
"""

import json
from collections.abc import Sequence
from typing import Final

from sds.landlord.postgres_commands import AS_ITS_USER, of_the_default

# Docker's Postgres images start the server twice, the first time on its local socket alone, so a
# server that answers over TCP is the one that stays.
IS_READY: Final = (
    'timeout {seconds} pg_isready --quiet --host=127.0.0.1 --username="$POSTGRES_USER"'
)
READ_ONLY: Final = "SET default_transaction_read_only = on;\n"
DESCRIBE_THE_SOURCE: Final = """
SELECT json_build_object(
  'version', current_setting('server_version'),
  'bytes', pg_database_size(current_database()),
  'roles', (SELECT json_agg(rolname ORDER BY rolname) FROM pg_roles WHERE rolname !~ '^pg_'));
"""
OTHER_DATABASES: Final = """
SELECT coalesce(json_agg(datname ORDER BY datname), '[]') FROM pg_database
  WHERE NOT datistemplate AND datname <> current_database();
"""
CONNECTED: Final = """
SELECT CASE WHEN pg_has_role('pg_read_all_stats', 'member')
  THEN coalesce(json_agg(DISTINCT host(client_addr)) FILTER (WHERE client_addr IS NOT NULL), '[]')
  END FROM pg_stat_activity;
"""
PREPARE: Final = (
    "timeout {seconds} psql --no-psqlrc --quiet --set=ON_ERROR_STOP=1 "
    f"{AS_ITS_USER} --dbname=postgres"
)


def ready_command(seconds: int) -> tuple[str, ...]:
    return ("sh", "-c", IS_READY.format(seconds=int(seconds)))


def source_command(seconds: int) -> tuple[str, ...]:
    """A line of JSON: the server's version, its default database's bytes, and its roles' names."""
    return of_the_default(READ_ONLY + DESCRIBE_THE_SOURCE, seconds)


def others_command(seconds: int) -> tuple[str, ...]:
    """A line of JSON: the names of the server's databases but its default one."""
    return of_the_default(READ_ONLY + OTHER_DATABASES, seconds)


def connected_command(seconds: int) -> tuple[str, ...]:
    """A line of JSON: the address of each client connected to the server over a network, whichever
    of its databases it uses; nothing when the server's user isn't let see every other's."""
    return of_the_default(READ_ONLY + CONNECTED, seconds)


def prepare_command(seconds: int) -> tuple[str, ...]:
    """Runs the statements on standard input as the server's own user."""
    return ("sh", "-c", PREPARE.format(seconds=int(seconds)))


def preparing(database: str, roles: Sequence[str]) -> bytes:
    """The statements that make the empty `database`, and each of `roles` the server lacks, with no
    password and no way to sign in: the backup says what each owns and may do."""
    names = json.dumps(list(roles)).replace("'", "''")
    return (
        "SELECT format('CREATE ROLE %I NOLOGIN', name)\n"
        f"  FROM json_array_elements_text('{names}') given (name)\n"
        "  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = name) \\gexec\n"
        f"CREATE DATABASE {database} TEMPLATE template0;\n"
    ).encode()
