"""The commands the landlord runs in a Postgres database's own container, for a dump, a restore,
and a role's password, and the fixed words it gives for how one failed.

Each runs as the database's own user over its local socket, which Coolify's Postgres trusts (Infra
Brain lesson 551), so no password is read, sent, or on a command line. Each is fixed text but a
whole number: the shell reads the user from the container's own environment, and a database's name
and a script reach it as arguments, never as part of its text. `timeout` stops each in its container
at its time limit, and a dump is cut off there past its size cap (`CUT_OFF`).

A record's dump and its manifest's facts are of one moment: `psql` opens a transaction, shares its
snapshot, and prints what the record holds (`record_manifest`), one line of JSON; `pg_dump` then
dumps that same snapshot to the same standard output, while the transaction is still open. The last
statement fails unless `pg_dump` exited 0, so its failure is the command's.
"""

import re
from typing import Final

# A database the landlord names in a command: never one that `psql` could take as an address.
DATABASE_NAME: Final = re.compile(r"[a-z_][a-z0-9_]{0,62}")
AS_ITS_USER: Final = '--no-password --username="$POSTGRES_USER"'
PSQL: Final = (
    'printf %s "$2" | '
    "timeout {seconds} psql --no-psqlrc --quiet --no-align --tuples-only --set=ON_ERROR_STOP=1 "
    f'{AS_ITS_USER} --dbname="$1"'
)
# Reads its statements from its own standard input.
FROM_INPUT: Final = (
    "timeout {seconds} psql --no-psqlrc --quiet --set=ON_ERROR_STOP=1 "
    f'--set=role="$2" {AS_ITS_USER} --dbname="$1"'
)
# Runs `{command}` and exits as it does, its output cut off after `{most}` bytes. `head` ends there,
# so the command's next write fails and it ends too. The shell waits for both, so once its own
# output has ended, nothing it ran is still running. A `head` that failed may have lost some of the
# output, so that's a failure whatever the command's own exit code.
CUT_OFF: Final = (
    "exec 4>&1; code=$({{ {{ {command}; echo $? >&3; }} | head -c {most} >&4; }} 3>&1) || exit 1; "
    "exit ${{code:-1}}"
)
# As `LIST_THE_TABLES`, for a database that isn't a record: each table's rows, and never a newest
# row's key, which can be content. One with no table lists none, and isn't an error.
COUNT_THE_TABLES: Final = """
SELECT coalesce(string_agg(format(
    'SELECT %L AS name, (SELECT count(*) FROM %s) AS rows', name, name), ' UNION ALL '),
    'SELECT NULL::text AS name, 0 AS rows WHERE false') AS each_table
FROM (
  SELECT format('%I.%I', n.nspname, c.relname) AS name
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE c.relkind IN ('r', 'p') AND n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
) tables \\gset
SELECT coalesce(json_object_agg(name, json_build_object('rows', rows, 'newest', NULL)
    ORDER BY name), '{}') FROM (:each_table) counted;
"""
# One query for each table outside Postgres's own schemas, whatever the migrations made: its name,
# its rows, and, when it has a time `at` and a primary key, its newest row's key and time.
LIST_THE_TABLES: Final = """
SET TimeZone = 'UTC';
SELECT string_agg(format(
    'SELECT %L AS name, (SELECT count(*) FROM %s) AS rows, %s AS newest', name, name,
    CASE WHEN has_a_time AND key IS NOT NULL THEN format(
      '(SELECT json_build_object(%s, ''at'', at) FROM %s ORDER BY at DESC, %s LIMIT 1)',
      key, name, key_in_order)
    ELSE 'NULL::json' END), ' UNION ALL ') AS each_table
FROM (
  SELECT format('%I.%I', n.nspname, c.relname) AS name,
    EXISTS (SELECT FROM pg_attribute a
      WHERE a.attrelid = c.oid AND a.attname = 'at' AND NOT a.attisdropped) AS has_a_time,
    k.key, k.key_in_order
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  CROSS JOIN LATERAL (
    SELECT string_agg(format('%L, %I', a.attname, a.attname), ', ' ORDER BY a.attnum) AS key,
      string_agg(format('%I::text COLLATE "C"', a.attname), ', ' ORDER BY a.attnum) AS key_in_order
    FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY (i.indkey)
    WHERE i.indrelid = c.oid AND i.indisprimary) k
  WHERE c.relkind IN ('r', 'p') AND n.nspname !~ '^pg_' AND n.nspname <> 'information_schema'
) tables \\gset
"""
DESCRIBE: Final = """
SELECT json_object_agg(name, json_build_object('rows', rows, 'newest', newest) ORDER BY name)
  FROM (:each_table) described;
"""
SAME_MOMENT: Final = """
SET idle_in_transaction_session_timeout = 0;
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT pg_export_snapshot() AS snapshot \\gset
\\setenv SNAPSHOT :snapshot
"""
DUMP_THAT_MOMENT: Final = (
    '\\! timeout {seconds} pg_dump --format=custom --snapshot="$SNAPSHOT" '
    f'{AS_ITS_USER} --dbname="$DATABASE"\n'
    "SELECT 1 / (:'SHELL_EXIT_CODE' = '0')::int \\g /dev/null\n"
)
# What makes a database not empty: anything a person or a migration put in it.
COUNT_WHAT_IT_HOLDS: Final = """
SELECT count(*) FROM (
  SELECT oid FROM pg_namespace
    WHERE nspname !~ '^pg_' AND nspname NOT IN ('information_schema', 'public')
  UNION ALL SELECT oid FROM pg_class WHERE relnamespace = to_regnamespace('public')
  UNION ALL SELECT oid FROM pg_proc WHERE pronamespace = to_regnamespace('public')
  UNION ALL SELECT oid FROM pg_type WHERE typnamespace = to_regnamespace('public')
  UNION ALL SELECT oid FROM pg_extension WHERE extname <> 'plpgsql'
  UNION ALL SELECT oid FROM pg_largeobject_metadata
) held;
"""
# All of it or none of it, and never a drop. What `pg_restore` leaves unread is read, so that the
# sender isn't cut off before the reason reaches it.
RESTORE: Final = (
    "timeout {seconds} pg_restore --single-transaction --exit-on-error "
    f'{AS_ITS_USER} --dbname="$1"; code=$?; cat > /dev/null; exit $code'
)
# A failure a tool names in its standard error, by words it writes for it, and the fixed reason the
# landlord gives in its place.
NOT_CONNECTED: Final = "it couldn't connect to the database"
DISCONNECTED: Final = "it lost its connection to the database"
NO_ROOM: Final = "its server ran out of disk space or memory"
NOT_SET_UP: Final = "its server isn't set up for something the backup needs, such as an extension"
FAILURES: Final = (
    (
        (
            b"server closed the connection",
            b"terminating connection",
            b"connection has been closed",
            b"no connection to the server",
            b"could not receive data from server",
            b"could not send data to server",
        ),
        DISCONNECTED,
    ),
    ((b"connection to server", b"could not connect"), NOT_CONNECTED),
    ((b"No space left on device", b"out of memory", b"out of shared memory"), NO_ROOM),
    (
        (
            b"shared_preload_libraries",
            b"could not open extension control file",
            b"could not access file",
        ),
        NOT_SET_UP,
    ),
    ((b"permission denied",), "it was refused part of the database"),
    ((b"server version mismatch",), "its version doesn't match the database's"),
    ((b'ERROR:  role "',), "a role the backup names isn't on the database's server"),
)


def pg_dump_command(seconds: int, most_bytes: int) -> tuple[str, ...]:
    """A dump of the container's default database, in `pg_dump`'s custom format, cut off one byte
    past `most_bytes`."""
    dump = (
        f"timeout {int(seconds)} pg_dump --format=custom --no-password "
        '--username="$POSTGRES_USER" --dbname="$POSTGRES_DB"'
    )
    return _cut_off(("sh", "-c", dump), most_bytes)


def record_dump_command(database: str, seconds: int, most_bytes: int) -> tuple[str, ...]:
    """A line of JSON that says what the record's `database` holds, then its dump, the two cut off
    together one byte past `most_bytes`."""
    dump = DUMP_THAT_MOMENT.format(seconds=int(seconds))
    script = SAME_MOMENT + LIST_THE_TABLES + DESCRIBE + dump
    whole = _in_shell('export DATABASE="$1"; ' + PSQL, seconds, database, script)
    return _cut_off(whole, most_bytes)


def counted_dump_command(seconds: int, most_bytes: int) -> tuple[str, ...]:
    """A line of JSON that says how many rows each table of the container's default database holds,
    then that database's dump, of the same moment, the two cut off together one byte past
    `most_bytes`."""
    script = SAME_MOMENT + COUNT_THE_TABLES + DUMP_THAT_MOMENT.format(seconds=int(seconds))
    return _cut_off(of_the_default(script, seconds), most_bytes)


def of_the_default(script: str, seconds: int) -> tuple[str, ...]:
    """Runs `script` in the container's default database, whose name only the container knows."""
    text = 'export DATABASE="$POSTGRES_DB"; set -- "$DATABASE" "$1"; ' + PSQL
    return ("sh", "-c", text.format(seconds=int(seconds)), "sh", script)


def rows_command(database: str, seconds: int) -> tuple[str, ...]:
    """The line of JSON that `counted_dump_command` starts with, alone, of `database`."""
    return _in_shell(PSQL, seconds, database, COUNT_THE_TABLES)


def describe_command(database: str, seconds: int) -> tuple[str, ...]:
    """The line of JSON that `record_dump_command` starts with, alone."""
    return _in_shell(PSQL, seconds, database, LIST_THE_TABLES + DESCRIBE)


def count_command(database: str, seconds: int) -> tuple[str, ...]:
    """How many things `database` holds: 0 for an empty one."""
    return _in_shell(PSQL, seconds, database, COUNT_WHAT_IT_HOLDS)


def restore_command(database: str, seconds: int) -> tuple[str, ...]:
    """Restores the dump on standard input into `database`, whole or not at all."""
    return _in_shell(RESTORE, seconds, database)


def role_password_command(role: str, seconds: int) -> tuple[str, ...]:
    """Runs the statements on standard input as the server's own user, with `role` as psql's
    variable of that name."""
    if DATABASE_NAME.fullmatch(role) is None:
        raise ValueError("a role's name is lowercase letters, digits, and underscores")
    return _in_shell(FROM_INPUT, seconds, "postgres", role)


def _in_shell(text: str, seconds: int, database: str, *more: str) -> tuple[str, ...]:
    if DATABASE_NAME.fullmatch(database) is None:
        raise ValueError("a database's name is lowercase letters, digits, and underscores")
    return ("sh", "-c", text.format(seconds=int(seconds)), "sh", database, *more)


def _cut_off(command: tuple[str, ...], most_bytes: int) -> tuple[str, ...]:
    """`command`, a shell's, with its output cut off one byte past `most_bytes`: that byte is how
    its reader knows there was more."""
    shell, option, text, *arguments = command
    return (shell, option, CUT_OFF.format(command=text, most=int(most_bytes) + 1), *arguments)


def restore_is_undone(code: int, errors: bytes) -> bool:
    """Whether a restore that exited `code`, not 0, is known to have left nothing: `pg_restore` ran,
    and reported an error of its own, which it exits 1 for. One that was killed or never ran exits
    otherwise, and one that couldn't connect, or lost its connection, can't say what the database
    did."""
    return code == 1 and _why(errors) not in (NOT_CONNECTED, DISCONNECTED)


def is_the_servers(errors: bytes) -> bool:
    """Whether a restore failed for what its server lacks, which says nothing of the backup."""
    return _why(errors) in (NO_ROOM, NOT_SET_UP)


def failed_reason(tool: str, code: int, errors: bytes) -> str:
    """Why `tool` failed, from its exit code and the first failure in `FAILURES` its standard error
    names, in fixed words alone."""
    why = _why(errors)
    return f"{tool} exited {code}" + ("" if why is None else f": {why}")


def _why(errors: bytes) -> str | None:
    """The first of the reasons in `FAILURES` that a tool's standard error names, if any."""
    named = (reason for words, reason in FAILURES if any(each in errors for each in words))
    return next(named, None)
