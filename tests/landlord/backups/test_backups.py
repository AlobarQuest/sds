"""The backup ask: one database dumped with `pg_dump` in its own container, stored in the client's
own bucket with the client's own credential, and the reply's time, size, checksum, and key. A
dump or an upload that fails is couldn't check, a dump past the cap or of another engine is
refused, and the dump's file is removed whatever the answer."""

import hashlib
import io
import json
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.landlord_backup import object_key
from sds.landlord.postgres_commands import pg_dump_command
from tests.landlord.backups.conftest import ASK_ID, MOST_BYTES, backup_body, place
from tests.landlord.conftest import log_lines

BEGAN = datetime(2026, 12, 15, 20, 0, tzinfo=UTC)


def test_a_backup_is_dumped_stored_in_the_clients_bucket_and_described(backing):
    status, reply = backing.ask(backup_body())
    assert status == 200
    key = object_key("a-database", BEGAN, ASK_ID)
    assert json.loads(reply) == {
        "resource": "a-database",
        "ask_id": ASK_ID,
        "time": BEGAN.isoformat(),
        "size": len(backing.dump),
        "sha256": hashlib.sha256(backing.dump).hexdigest(),
        "key": key,
    }
    assert backing.docker.executed == [("dbuuida1", pg_dump_command(60, MOST_BYTES))]
    assert backing.storage.buckets == {"sds-client-a": {key: backing.dump}}
    key_id = backing.credentials["client-a"][0]
    assert ("put", "sds-client-a", key_id, key) in backing.storage.calls


def test_the_dumps_file_is_removed_once_its_stored(backing):
    assert backing.ask(backup_body())[0] == 200
    assert list(backing.dumps.iterdir()) == []


def test_a_dump_that_fails_is_couldnt_check_stores_nothing_and_leaves_no_file(backing):
    backing.docker.programs["sh"] = lambda root, arguments: (1, b"half a dump")
    assert backing.ask(backup_body()) == (503, b"")
    assert backing.storage.buckets == {}
    assert list(backing.dumps.iterdir()) == []


@pytest.mark.parametrize(
    ("errors", "reason"),
    [
        (
            b'pg_dump: error: connection to server on socket "/run/x" failed: made-up\n',
            "pg_dump exited 1: it couldn't connect to the database",
        ),
        (
            b"pg_dump: error: query failed: ERROR:  permission denied for table made_up\n",
            "pg_dump exited 1: it was refused part of the database",
        ),
        (
            b"pg_dump: error: aborting because of server version mismatch\n",
            "pg_dump exited 1: its version doesn't match the database's",
        ),
        (b"pg_dump: error: made-up words no list names\n", "pg_dump exited 1"),
        (b"", "pg_dump exited 1"),
    ],
)
def test_a_dump_that_fails_logs_a_fixed_reason_for_what_pg_dump_wrote(
    backing, capsys, errors, reason
):
    backing.docker.programs["sh"] = lambda root, arguments: (1, b"", errors)
    assert backing.ask(backup_body()) == (503, b"")
    [line] = log_lines(capsys.readouterr())
    assert line["reason"] == reason


def test_a_dump_that_wrote_errors_but_exited_0_is_stored(backing):
    backing.docker.programs["sh"] = lambda root, arguments: (0, backing.dump, b"a warning\n")
    assert backing.ask(backup_body())[0] == 200


def test_a_dump_docker_cant_run_is_couldnt_check(backing):
    backing.docker.failing.add("execute_into")
    assert backing.ask(backup_body()) == (503, b"")
    assert backing.storage.buckets == {}


def test_an_empty_dump_is_couldnt_check(backing):
    backing.docker.programs["sh"] = lambda root, arguments: (0, b"")
    assert backing.ask(backup_body()) == (503, b"")
    assert backing.storage.buckets == {}


def test_an_upload_that_fails_is_couldnt_check_and_leaves_no_file(backing):
    backing.storage.failing.add("put")
    assert backing.ask(backup_body()) == (503, b"")
    assert list(backing.dumps.iterdir()) == []
    assert backing.running.launches.journal.read_backup("client-a", ASK_ID) is None


def test_a_dump_past_the_cap_is_refused_too_large_and_leaves_no_file(backing):
    backing.docker.programs["sh"] = lambda root, arguments: (0, b"x" * (MOST_BYTES + 1))
    status, reply = backing.ask(backup_body())
    assert (status, json.loads(reply)) == (403, {"refused": "too_large"})
    assert backing.storage.buckets == {}
    assert list(backing.dumps.iterdir()) == []


def test_a_database_of_another_engine_is_refused_and_not_dumped(backing):
    backing.running.hosting.engines["dbuuida1"] = "standalone-mysql"
    status, reply = backing.ask(backup_body())
    assert (status, json.loads(reply)) == (403, {"refused": "not_postgres"})
    assert backing.dumped == []


def test_an_engine_the_hosting_cant_give_is_couldnt_check(backing):
    backing.running.hosting.failing = True
    assert backing.ask(backup_body()) == (503, b"")
    assert backing.dumped == []


def test_a_client_with_no_bucket_is_couldnt_check_and_nothing_is_dumped(backing):
    buckets = backing.running.paths["clients"].parent / "buckets.toml"
    buckets.write_text(buckets.read_text().split("\n\n")[1])
    assert backing.ask(backup_body()) == (503, b"")
    assert backing.dumped == []


def test_a_buckets_file_that_cant_be_read_is_couldnt_check(backing):
    (backing.running.paths["clients"].parent / "buckets.toml").write_text("not toml [")
    assert backing.ask(backup_body()) == (503, b"")
    assert backing.dumped == []


@pytest.mark.parametrize("value", [None, "no-colon-in-it", "short:short"])
def test_a_credential_not_placed_or_not_of_its_shape_is_couldnt_check(backing, tmp_path, value):
    placed = tmp_path / "r2-client-a"
    placed.chmod(0o600)
    placed.unlink()
    if value is not None:
        place(placed, value)
    assert backing.ask(backup_body()) == (503, b"")
    assert backing.dumped == []


def test_a_landlord_with_no_backups_set_is_couldnt_check(landlord):
    landlord.launches.journal.write_created(
        "a-database",
        {"client": "client-a", "kind": "database", "uuid": "dbuuida1"}
        | {"cpu_millicores": 1, "memory_mib": 1},
    )
    assert landlord.ask("/v1/backup", backup_body()) == (503, b"")


@pytest.mark.parametrize(
    "body",
    [
        {"resource": "a-database"},
        {"resource": "a-database", "ask_id": ASK_ID, "host": "db.example.test"},
        {"resource": "A Database", "ask_id": ASK_ID},
        {"resource": "a-database", "ask_id": "Not An Id"},
        {"resource": "a-database", "ask_id": 7},
        b"not json",
    ],
)
def test_a_body_not_of_the_contract_is_400_and_nothing_is_dumped(backing, body):
    status, reply = backing.running.ask("/v1/backup", body)
    assert (status, reply) == (400, b"")
    assert backing.dumped == []


def test_a_full_disk_is_couldnt_check_with_its_reason(backing, monkeypatch, capsys):
    """The last bytes stay in the file's buffer, and closing it tries to write them again."""
    full = OSError(28, "No space left on device")

    class Full(io.BytesIO):
        def flush(self):
            raise full

        def close(self):
            raise full

        def seek(self, *given):
            raise full

    monkeypatch.setattr("sds.landlord.dumps.tempfile.TemporaryFile", lambda dir: Full())
    assert backing.ask(backup_body()) == (503, b"")
    [line] = log_lines(capsys.readouterr())
    assert line["reason"] == "the dump's file failed: OSError"


def test_the_dump_is_stopped_in_its_container_at_the_time_limit():
    command = pg_dump_command(900, MOST_BYTES)
    assert command[:2] == ("sh", "-c")
    assert "timeout 900 pg_dump --format=custom --no-password " in command[2]
