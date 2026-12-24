"""A record's backup and its restore, in real PostgreSQL: the manifest is of the dump's own moment
and holds no content, a database that holds anything is never written to, and a dump or a restored
record that isn't the one backed up is never passed."""

import hashlib
import json
from dataclasses import replace
from datetime import datetime

import pytest
from sqlalchemy import text

from sds.checks.result import Answer
from sds.landlord.created import DATABASE, created_record
from sds.landlord.record_manifest import manifest_from, manifest_key
from sds.landlord.vendors import Executed, VendorFailed
from sds.record.samples import every_kind
from tests.landlord.conftest import log_lines
from tests.landlord.restore.conftest import CONTAINER, IDS, RESOURCE, SCRATCH, WORKS


def scalar(database, query):
    with database.engine().connect() as connection:
        return connection.execute(text(query)).scalar_one()


def held(database):
    """How many tables a person or a migration put in the database."""
    return scalar(
        database,
        "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog', "
        "'information_schema')",
    )


def test_a_record_is_dumped_by_its_own_name_with_a_manifest_beside_it(recording):
    key = recording.backed_up()
    assert set(recording.objects) == {key, manifest_key(key)}
    dump = recording.objects[key]
    assert dump.startswith(b"PGDMP")
    given = json.loads(recording.objects[manifest_key(key)])
    assert (given["size"], given["sha256"]) == (len(dump), hashlib.sha256(dump).hexdigest())
    tables = given["tables"]
    assert set(tables) == {"record.entries", "record.member_entries", "public.alembic_version"}
    for name, table in tables.items():
        assert table["rows"] == scalar(recording.record, f"SELECT count(*) FROM {name}")
    newest = tables["record.entries"]["newest"]
    assert set(newest) == {"work", "number", "at"}
    assert datetime.fromisoformat(newest["at"]) == scalar(
        recording.record, "SELECT max(at) FROM record.entries"
    )
    assert set(tables["record.member_entries"]["newest"]) == {"client", "member", "number", "at"}
    assert tables["public.alembic_version"]["newest"] is None


def test_an_entry_added_after_the_snapshot_is_in_neither_the_dump_nor_the_manifest(
    recording, tmp_path, monkeypatch
):
    """`pg_dump` here adds an entry before it starts, after the manifest's counts were read."""
    rows = scalar(recording.record, "SELECT count(*) FROM record.entries")
    real = recording.docker.settings["PATH"]
    tools = tmp_path / "tools"
    tools.mkdir()
    late = tools / "pg_dump"
    late.write_text(
        "#!/bin/sh\n"
        f'PATH="{real}"\n'
        'psql -X -q --username="$POSTGRES_USER" --dbname="$DATABASE" >&2 -c "'
        "INSERT INTO record.entries (work, kind, stage, round, name, by_kind, by_name, at, zone, "
        "body) VALUES ('late', 'Moved', 'Intake', 1, '', 'an instance', 'i', now(), '+00:00', "
        "'{}')\" || exit 9\n"
        'exec pg_dump "$@"\n'
    )
    late.chmod(0o755)
    recording.docker.settings["PATH"] = f"{tools}:{real}"
    key = recording.backed_up()
    recording.docker.settings["PATH"] = real
    assert scalar(recording.record, "SELECT count(*) FROM record.entries") == rows + 1
    manifest = manifest_from(recording.objects[manifest_key(key)])
    assert manifest is not None
    assert manifest.tables["record.entries"]["rows"] == rows
    empty = recording.server.make_database()
    assert recording.restore(key, empty).answer is Answer.PASSED
    assert scalar(empty, "SELECT count(*) FROM record.entries") == rows


def test_a_pg_dump_that_fails_after_the_facts_were_read_stores_nothing(recording, tmp_path):
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "pg_dump").write_text("#!/bin/sh\necho half a dump\nexit 1\n")
    (tools / "pg_dump").chmod(0o755)
    recording.docker.settings["PATH"] = f"{tools}:{recording.docker.settings['PATH']}"
    answer = recording.back_up()
    assert (answer.status, recording.objects) == (503, {})


def test_a_database_that_isnt_a_record_is_not_stored_as_one(recording):
    source_of_nothing = recording.server.make_database()
    recording.record = source_of_nothing
    answer = recording.back_up()
    assert (answer.status, recording.objects) == (503, {})


@pytest.mark.parametrize(
    "made",
    [
        "CREATE TABLE public.left_over (one int)",
        "CREATE SCHEMA left_over",
        "CREATE FUNCTION public.left_over() RETURNS int LANGUAGE sql RETURN 1",
        "CREATE TYPE public.left_over AS ENUM ('one')",
        "SELECT lo_create(0)",
    ],
)
def test_a_database_that_holds_anything_is_refused_before_it_is_written_to(recording, made):
    key = recording.backed_up()
    used = recording.server.make_database()
    with used.engine().begin() as connection:
        connection.execute(text(made))
    tables = held(used)
    result = recording.restore(key, used)
    assert result.answer is Answer.FAILED
    assert "isn't empty" in result.reason
    assert recording.docker.restored() == []
    assert held(used) == tables
    used.close()


def test_the_live_record_is_refused_and_unchanged(recording):
    key = recording.backed_up()
    before = [recording.record.rows(work, "number, *") for work in WORKS]
    assert recording.restore(key, recording.record).answer is Answer.FAILED
    assert [recording.record.rows(work, "number, *") for work in WORKS] == before


def refused_before_anything_ran(recording, key, container):
    """The result of a restore into an empty database in `container`, which ran nothing."""
    empty = recording.server.make_database()
    ran, called = len(recording.docker.executed), len(recording.storage.calls)
    result = recording.restore(key, empty, container)
    assert (len(recording.docker.executed), len(recording.storage.calls)) == (ran, called)
    assert held(empty) == 0
    empty.close()
    return result


@pytest.mark.parametrize("container", [CONTAINER, IDS[CONTAINER]])
def test_the_live_records_container_is_refused_even_for_an_empty_database(recording, container):
    result = refused_before_anything_ran(recording, recording.backed_up(), container)
    assert result.answer is Answer.FAILED
    assert "client-a's live record" in result.reason


@pytest.mark.parametrize("client", ["client-a", "client-b"])
def test_any_clients_databases_container_is_refused(recording, client):
    key = recording.backed_up()
    made = created_record(client, DATABASE, SCRATCH, 1, 1)
    recording.landlord.launches.journal.write_created("made-up-database", made)
    result = refused_before_anything_ran(recording, key, SCRATCH)
    assert result.answer is Answer.FAILED
    assert f"{client}'s database made-up-database" in result.reason


@pytest.mark.parametrize("broken", ["list", "records", "container"])
def test_a_restore_that_cant_tell_whose_container_it_is_couldnt_check(recording, broken):
    key, container = recording.backed_up(), SCRATCH
    if broken == "list":
        # The landlord's asks fall back to the last good list, which this one was.
        recording.landlord.clients.read()
        recording.clients.write_text("not toml [")
    elif broken == "records":
        recording.landlord.launches.journal.write_created("made-up", {"client": "client-a"})
    else:
        container = "no-such-container"
    result = refused_before_anything_ran(recording, key, container)
    assert (result.answer, bool(result.reason)) == (Answer.COULDNT_CHECK, True)


@pytest.mark.parametrize(
    ("code", "errors", "answer"),
    [
        (1, b"pg_restore: error: connection to server failed: made up", Answer.COULDNT_CHECK),
        (1, b"pg_restore: error: server closed the connection unexpectedly", Answer.COULDNT_CHECK),
        (1, b"FATAL:  terminating connection due to made-up reasons", Answer.COULDNT_CHECK),
        (124, b"", Answer.COULDNT_CHECK),
        (127, b"", Answer.COULDNT_CHECK),
        (137, b"", Answer.COULDNT_CHECK),
        (143, b"", Answer.COULDNT_CHECK),
        (1, b"pg_restore: error: made-up words no list names", Answer.FAILED),
        (1, b"pg_restore: error: permission denied for schema made_up", Answer.FAILED),
    ],
)
def test_only_a_pg_restore_that_ran_and_reported_an_error_is_failed(
    recording, tmp_path, code, errors, answer
):
    key, empty = recording.backed_up(), recording.server.make_database()
    recording.docker.execute_from = lambda *given: Executed(code, errors, False)
    result = recording.restore(key, empty)
    assert result.answer is answer
    undone, look = "is undone" in result.reason, "look at what" in result.reason
    assert (undone, look) == (answer is Answer.FAILED, answer is Answer.COULDNT_CHECK)
    empty.close()


def test_a_pg_restore_killed_in_its_container_is_couldnt_check(recording, tmp_path):
    key, empty = recording.backed_up(), recording.server.make_database()
    tool(recording, tmp_path, "pg_restore", "kill -KILL $$")
    result = recording.restore(key, empty)
    assert result.answer is Answer.COULDNT_CHECK
    assert "look at what the database holds" in result.reason
    empty.close()


def tool(recording, tmp_path, name, script):
    """Puts a stand-in for one of PostgreSQL's tools ahead of it in the container."""
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / name).write_text(f"#!/bin/sh\n{script}\n")
    (tools / name).chmod(0o755)
    recording.docker.settings["PATH"] = f"{tools}:{recording.docker.settings['PATH']}"


def test_a_dump_changed_in_the_bucket_is_failed_and_never_restored(recording):
    key = recording.backed_up()
    dump = recording.objects[key]
    recording.objects[key] = dump[:-1] + bytes([dump[-1] ^ 1])
    empty = recording.server.make_database()
    result = recording.restore(key, empty)
    assert result.answer is Answer.FAILED
    assert recording.docker.restored() == []
    assert held(empty) == 0
    empty.close()


def with_manifest(recording, key, **changed):
    manifest = manifest_from(recording.objects[manifest_key(key)])
    assert manifest is not None
    recording.objects[manifest_key(key)] = replace(manifest, **changed).as_json()


def test_a_dump_that_cant_be_restored_whole_leaves_the_database_empty(recording):
    """Its end is gone, and its manifest agrees, so only `pg_restore` can tell."""
    key = recording.backed_up()
    dump = recording.objects[key][:-64]
    recording.objects[key] = dump
    with_manifest(recording, key, size=len(dump), sha256=hashlib.sha256(dump).hexdigest())
    empty = recording.server.make_database()
    result = recording.restore(key, empty)
    assert result.answer is Answer.FAILED
    assert held(empty) == 0
    empty.close()


def test_a_missing_role_is_named_as_the_reason_and_the_database_stays_empty(recording):
    key = recording.backed_up()
    empty = recording.server.make_database()
    owner = recording.server.owner
    recording.server.run(f"ALTER ROLE {owner} RENAME TO {owner}_away")
    try:
        result = recording.restore(key, empty)
    finally:
        recording.server.run(f"ALTER ROLE {owner}_away RENAME TO {owner}")
    assert result.answer is Answer.FAILED
    assert "a role the backup names isn't on the database's server" in result.reason
    assert held(empty) == 0
    empty.close()


@pytest.mark.parametrize("change", ["rows", "newest"])
def test_a_restored_record_that_isnt_what_the_manifest_says_is_failed(recording, change):
    key = recording.backed_up()
    manifest = manifest_from(recording.objects[manifest_key(key)])
    assert manifest is not None
    entries = dict(manifest.tables["record.entries"])
    entries[change] = entries["rows"] + 1 if change == "rows" else entries["newest"] | {"number": 0}
    with_manifest(recording, key, tables={**manifest.tables, "record.entries": entries})
    result = recording.restore(key, recording.server.make_database())
    assert result.answer is Answer.FAILED
    assert "record.entries" in result.reason


@pytest.mark.parametrize("missing", ["dump", "manifest"])
def test_a_backup_that_isnt_there_is_couldnt_check(recording, missing):
    key = recording.backed_up()
    del recording.objects[key if missing == "dump" else manifest_key(key)]
    empty = recording.server.make_database()
    assert recording.restore(key, empty).answer is Answer.COULDNT_CHECK
    assert recording.docker.restored() == []


def test_a_database_that_isnt_there_is_couldnt_check(recording):
    key = recording.backed_up()
    gone = recording.server.make_database()
    recording.server.run(f"DROP DATABASE {gone.name}")
    result = recording.restore(key, gone)
    assert result.answer is Answer.COULDNT_CHECK
    assert "couldn't connect" in result.reason


def test_what_is_restored_and_where_is_said_before_anything_is_written(recording, capsys):
    key = recording.backed_up()
    empty = recording.server.make_database()
    capsys.readouterr()
    said = []

    def look(command):
        if "pg_restore" in command[2]:
            said.extend(log_lines(capsys.readouterr()))

    recording.docker.before = look
    assert recording.restore(key, empty).answer is Answer.PASSED
    [line] = [each for each in said if each["event"] == "restoring a backup"]
    assert (line["client"], line["backup"]) == ("client-a", key)
    assert (line["container"], line["database"]) == (SCRATCH, empty.name)
    assert line["rows"]["record.entries"] == len(WORKS) * len(every_kind("any"))


def test_a_records_backups_are_kept_for_its_own_time_and_go_with_their_manifests(recording):
    old, kept = (f"{RESOURCE}/{at}T000000Z.made-up" for at in ("20261114", "20261117"))
    for each in (old, kept):
        recording.objects[f"{each}.dump"] = recording.objects[f"{each}.manifest.json"] = b"made up"
    # Its dump's upload was the last thing that worked, or its manifest outlived it.
    recording.objects[f"{RESOURCE}/20261101T000000Z.alone.manifest.json"] = b"made up"
    key = recording.backed_up()
    assert key.startswith(f"{RESOURCE}/20261215T200000Z")
    assert set(recording.objects) == {
        key,
        manifest_key(key),
        f"{kept}.dump",
        f"{kept}.manifest.json",
    }


def test_a_database_filled_during_the_download_is_refused(recording):
    key = recording.backed_up()
    used = recording.server.make_database()
    get_into = recording.storage.get_into

    def meanwhile(*arguments):
        get_into(*arguments)
        with used.engine().begin() as connection:
            connection.execute(text("CREATE TABLE public.left_over (one int)"))

    recording.storage.get_into = meanwhile
    result = recording.restore(key, used)
    assert (result.answer, held(used)) == (Answer.FAILED, 1)
    assert recording.docker.restored() == []
    used.close()


def test_a_restore_that_cant_be_compared_says_the_backup_is_restored(recording):
    key = recording.backed_up()
    empty = recording.server.make_database()

    def after(command):
        if recording.docker.restored():
            raise VendorFailed("Docker gave no answer: made up")

    recording.docker.before = after
    result = recording.restore(key, empty)
    assert result.answer is Answer.COULDNT_CHECK
    assert "the backup is restored" in result.reason
    empty.close()
