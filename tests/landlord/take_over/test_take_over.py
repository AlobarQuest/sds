"""The takeover's list and its proof, on a real PostgreSQL: a whole run reads and changes nothing,
the list says everything it couldn't read, and only a copy that's whole passes."""

import json

import pytest

from sds.checks.result import Answer
from tests.landlord.conftest import log_lines
from tests.landlord.take_over.conftest import APP, APPS, DATABASE, DATABASES, IMAGE, TABLES


def rows(taking):
    return {
        name: taking.on(taking.source.name, f"SELECT count(*) FROM {name}")[0][0] for name in TABLES
    }


def test_a_whole_run_passes_and_lists_what_there_is(taking):
    result = taking.run()
    assert result.answer is Answer.PASSED, result.reason
    kept = taking.kept()
    listed = kept["list"]
    assert listed["app"] == {"uuid": APP, "name": "Made-up shop"}
    assert listed["source"] == {"repository": "made-up-owner/shop", "branch": "main"}
    assert listed["domains"] == ["https://shop.example.test", "https://www.shop.example.test"]
    assert listed["settings"] == ["API_KEY", "BUILD_ONLY", "CACHE_URL", "DATABASE_URL"]
    assert [(each["kind"], each["mount_path"]) for each in listed["storage"]] == [
        ("file", "/app/shop.conf"),
        ("volume", "/app/uploads"),
    ]
    assert listed["networks"] == {"joined": ["by-hand", "coolify"], "hosting": ["coolify"]}
    assert listed["other_database_hosts"] == {"cache.example.test": ["CACHE_URL"]}
    [database] = listed["databases"]
    assert (database["uuid"], database["engine"]) == (DATABASE, "PostgreSQL")
    version = taking.on("postgres", "SHOW server_version")[0][0]
    assert database["version"] == version.split()[0]
    assert database["image"] == IMAGE


def test_the_proof_kept_says_what_was_stored_and_compared(taking):
    taking.run()
    [proof] = taking.kept()["proofs"]
    assert (proof["database"], proof["answer"]) == (DATABASE, "passed")
    assert proof["tables"] == TABLES == rows(taking)
    stored = taking.objects[proof["backup"]["key"]]
    assert stored.startswith(b"PGDMP")
    assert proof["backup"]["size"] == len(stored)
    assert {"time", "sha256"} <= set(proof["backup"])


def test_a_whole_run_sends_the_hosting_and_the_source_only_reads(taking):
    before = rows(taking)
    standing = dict(taking.docker.standing)
    assert taking.run().answer is Answer.PASSED
    assert taking.coolify.sent
    assert {(each.method, each.body) for each in taking.coolify.sent} == {("GET", b"")}
    # The source refuses any write (`conftest`), and it's as it was.
    assert rows(taking) == before
    assert taking.docker.standing == standing
    # The one container made, started, or removed is the proof's own.
    [created] = [name for what, name in taking.docker.did if what == "create"]
    assert taking.docker.did == [("create", created), ("start", created), ("remove", created)]
    assert created.startswith("proof-")


def test_a_row_added_after_the_dump_began_isnt_a_difference(taking):
    def add_one(command):
        if "pg_restore" in " ".join(command):
            taking.on(
                taking.source.name,
                "SET TRANSACTION READ WRITE; INSERT INTO shop.empty VALUES (1)",
            )

    taking.docker.before = add_one
    assert taking.run().answer is Answer.PASSED
    assert rows(taking)["shop.empty"] == 1


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ("DELETE FROM public.people WHERE id = 'two'", "public.people has 2 rows, not 3"),
        ("DROP TABLE shop.empty", "shop.empty is in the backup alone"),
    ],
)
def test_a_copy_with_a_row_or_a_table_missing_fails(taking, change, said):
    taking.docker.after_restore = lambda copy: taking.on(copy, change)
    result = taking.run()
    assert result.answer is Answer.FAILED
    assert said in result.reason
    assert taking.kept()["proofs"][0]["answer"] == "failed"


def test_a_backup_that_changed_in_the_bucket_fails(taking):
    get_into = taking.storage.get_into

    def changed(bucket, credential, key, size, into):
        get_into(bucket, credential, key, size - 1, into)
        into.write(b"x")

    taking.storage.get_into = changed
    result = taking.run()
    assert result.answer is Answer.FAILED
    assert "isn't the one that was stored" in result.reason
    assert taking.docker.did == []


@pytest.mark.parametrize("failing", ["create_proof", "start"])
def test_a_restore_that_cant_run_is_couldnt_check(taking, failing):
    taking.docker.failing.add(failing)
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert taking.docker.proofs == {}
    assert taking.kept()["proofs"][0]["answer"] == "couldn't check"


@pytest.mark.parametrize(
    ("code", "said", "answer"),
    [
        (1, b"ERROR:  made up", Answer.FAILED),
        (1, b"ERROR:  x must be loaded via shared_preload_libraries", Answer.COULDNT_CHECK),
        (1, b"ERROR:  could not extend file: No space left on device", Answer.COULDNT_CHECK),
        (1, b"server closed the connection", Answer.COULDNT_CHECK),
        (124, b"", Answer.COULDNT_CHECK),
    ],
)
def test_a_backup_pg_restore_refuses_fails_and_one_it_couldnt_finish_doesnt(
    taking, monkeypatch, code, said, answer
):
    real = taking.docker._local

    def local(command, given):
        return (code, b"", said) if "pg_restore" in " ".join(command) else real(command, given)

    monkeypatch.setattr(taking.docker, "_local", local)
    result = taking.run()
    assert result.answer is answer
    assert f"pg_restore exited {code}" in result.reason
    assert taking.docker.proofs == {}


def test_a_throwaway_database_thats_never_ready_is_couldnt_check(taking, monkeypatch):
    monkeypatch.setattr("sds.landlord.backup_proof.READY_SECONDS", 2)
    slept = []
    monkeypatch.setattr("sds.landlord.backup_proof.time.sleep", slept.append)
    taking.docker.not_ready = 10
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "wasn't ready" in result.reason
    assert len(slept) == 2
    assert taking.docker.proofs == {}


def test_a_backup_that_cant_be_stored_is_couldnt_check(taking):
    taking.storage.failing.add("put")
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "couldn't be backed up" in result.reason
    assert taking.docker.did == []


def test_no_room_for_the_copy_is_couldnt_check_before_any_backup(taking):
    result = taking.run(kept_free_mib=2**40)
    assert result.answer is Answer.COULDNT_CHECK
    assert "no room" in result.reason
    assert taking.objects == {}


def test_a_database_with_no_tables_isnt_a_pass(taking):
    empty = taking.server.make_database()
    taking.docker.source = empty.name
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "no tables" in result.reason
    empty.close()


def test_a_database_with_thousands_of_tables_is_proven(taking):
    make = "DO $$ BEGIN FOR n IN 1..1500 LOOP EXECUTE format('CREATE TABLE many.%I (n int)',"
    many = f"{make} 'a_table_with_a_rather_long_name_' || n); END LOOP; END $$"
    taking.on(taking.source.name, f"SET TRANSACTION READ WRITE; CREATE SCHEMA many; {many}")
    result = taking.run()
    assert result.answer is Answer.PASSED, result.reason
    assert len(taking.kept()["proofs"][0]["tables"]) == 1500 + len(TABLES)


def test_tables_past_the_cap_are_couldnt_check_and_it_says_so(taking, monkeypatch):
    monkeypatch.setattr("sds.landlord.dumps.MOST_COUNTED_LINE", 20)
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "says of its tables runs past 20 bytes" in result.reason
    assert taking.objects == {}


def test_a_server_with_another_database_isnt_a_pass(taking):
    taking.docker.others = ["other_shop", "postgres"]
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "other_shop" in result.reason and "postgres" not in result.reason


@pytest.mark.parametrize(
    ("path", "part"),
    [
        (APPS, "domains"),
        (APPS, "source"),
        (f"{APPS}/storages", "storage"),
        (f"{APPS}/envs", "settings"),
    ],
)
def test_what_couldnt_be_read_says_so_in_its_place(taking, path, part):
    del taking.coolify.replies[path]
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert taking.kept()["list"][part] == {"couldnt_check": "Coolify answered 404, not 200"}
    # The database is proven all the same, and the answer still isn't a pass.
    assert taking.kept()["proofs"][0]["answer"] == "passed"


def test_a_database_whose_version_cant_be_read_is_couldnt_check_and_not_backed_up(taking):
    taking.docker.failing.add("pinned_image")
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "couldnt_check" in taking.kept()["list"]["databases"][0]["version"]
    assert taking.objects == {}


def test_a_setting_whose_database_host_cant_be_read_is_named(taking):
    taking.coolify.replies[f"{APPS}/envs"].append({"key": "LOCKED"})
    result = taking.run()
    assert result.answer is Answer.COULDNT_CHECK
    assert "LOCKED" in result.reason
    assert taking.kept()["list"]["settings_whose_host_couldnt_be_checked"] == ["LOCKED"]


def test_an_app_with_no_database_given_is_only_listed(taking):
    result = taking.run(databases=())
    assert result.answer is Answer.PASSED
    assert "no database was given" in result.examined
    listed = taking.kept()["list"]
    assert listed["other_database_hosts"].keys() == {"cache.example.test", DATABASE}
    assert taking.objects == {}


def test_the_same_content_has_the_same_fingerprint_and_a_change_another(taking, capsys):
    def fingerprint():
        taking.run(databases=())
        [line] = [
            line
            for line in log_lines(capsys.readouterr())
            if line["event"] == "what a takeover would take"
        ]
        assert taking.kept()["fingerprint"] == line["fingerprint"]
        assert taking.kept()["list"] == json.loads(json.dumps(line["list"]))
        return line["fingerprint"]

    first = fingerprint()
    taking.landlord.launches.now.move(3600)
    for each in ("envs", "destinations"):
        taking.coolify.replies[f"{APPS}/{each}"].reverse()
    assert fingerprint() == first
    taking.coolify.replies[APPS]["fqdn"] = "https://shop.example.test"
    assert fingerprint() != first


def test_an_untested_coolify_is_couldnt_check(taking):
    taking.landlord.coolifys_version._read = lambda: "9.9.9"
    assert taking.run().answer is Answer.COULDNT_CHECK
    assert taking.docker.executed == []
    assert DATABASES not in {each.url for each in taking.coolify.sent}
