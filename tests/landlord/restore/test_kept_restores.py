"""A good restore leaves a trace: the landlord keeps the last one of each database, and nothing else
is kept as one. A member's database's backup has no manifest, so it's checked by the reply the
landlord kept when it stored it."""

import hashlib
import json

import pytest

from sds.checks.result import Answer
from sds.landlord import kept_restores
from tests.landlord.conftest import Clock
from tests.landlord.restore.conftest import ASK, MEMBERS, RESOURCE
from tests.landlord.test_settings import GOOD

NOW = Clock()()


def the_kept(recording, key, database):
    return {
        "database": database,
        "sha256": hashlib.sha256(recording.objects[key]).hexdigest(),
        "time": NOW.isoformat(),
    }


def test_a_good_restore_of_a_record_is_kept(recording):
    key = recording.backed_up()
    assert recording.restore(key, recording.server.make_database()).answer is Answer.PASSED
    assert recording.kept()["restores"] == [the_kept(recording, key, RESOURCE)]


def test_a_members_database_is_restored_by_the_reply_kept_and_the_restore_is_kept(recording):
    key = recording.back_up_a_members()
    assert set(recording.objects) == {key}
    empty = recording.server.make_database()
    result = recording.restore(key, empty)
    assert (result.answer, result.reason) == (Answer.PASSED, "")
    assert "no rows to compare" in result.examined
    assert recording.kept()["restores"] == [the_kept(recording, key, MEMBERS)]


def test_the_next_good_restore_takes_the_place_of_the_one_before(recording):
    first = recording.back_up_a_members()
    assert recording.restore(first, recording.server.make_database()).answer is Answer.PASSED
    second = recording.back_up_a_members(ask_id="another-made-up-backup")
    assert recording.restore(second, recording.server.make_database()).answer is Answer.PASSED
    assert recording.kept()["restores"] == [the_kept(recording, second, MEMBERS)]


def test_a_members_dump_changed_in_the_bucket_is_failed_and_not_kept(recording):
    key = recording.back_up_a_members()
    dump = recording.objects[key]
    recording.objects[key] = dump[:-1] + bytes([dump[-1] ^ 1])
    result = recording.restore(key, recording.server.make_database())
    assert result.answer is Answer.FAILED
    assert (recording.docker.restored(), recording.kept()["restores"]) == ([], [])


@pytest.mark.parametrize("broken", ["gone", "of another key", "damaged"])
def test_a_members_backup_with_no_whole_reply_kept_is_couldnt_check(recording, broken):
    key = recording.back_up_a_members()
    journal = recording.landlord.launches.journal
    [file] = (journal._folder / "backups").iterdir()
    if broken == "gone":
        file.unlink()
    elif broken == "damaged":
        file.write_text(json.dumps({"resource": MEMBERS}))
    else:
        reply = journal.read_backup("client-a", ASK)
        key = key.replace("20261215", "20261214")
        assert reply["key"] != key
    result = recording.restore(key, recording.server.make_database())
    assert result.answer is Answer.COULDNT_CHECK
    assert (recording.docker.restored(), recording.kept()["restores"]) == ([], [])


def test_a_members_backup_that_holds_no_table_is_couldnt_check_and_not_kept(recording):
    key = recording.back_up_a_members(held=recording.server.make_database())
    result = recording.restore(key, recording.server.make_database())
    assert result.answer is Answer.COULDNT_CHECK
    assert "no table" in result.reason
    assert recording.kept()["restores"] == []


def test_a_good_restore_that_cant_be_kept_is_couldnt_check(recording):
    key = recording.back_up_a_members()
    (recording.landlord.launches.journal._folder / "restores").write_text("not a folder")
    result = recording.restore(key, recording.server.make_database())
    assert result.answer is Answer.COULDNT_CHECK
    assert "couldn't be kept" in result.reason


SHA256 = "ab" * 32
WHOLE = {"client": "client-a", "database": MEMBERS, "sha256": SHA256, "time": NOW.isoformat()}


def shown(tmp_path, capsys, *more):
    settings = GOOD | {"SDS_LANDLORD_STATE": str(tmp_path)}
    code = kept_restores.main(["--client", "client-a", *more], settings)
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    return code, lines


def place(tmp_path, folder, name, content):
    (tmp_path / folder).mkdir(exist_ok=True)
    (tmp_path / folder / f"{name}.json").write_text(json.dumps(content))


def test_the_command_prints_the_clients_restores_alone_and_changes_nothing(tmp_path, capsys):
    place(tmp_path, "restores", f"client-a.{MEMBERS}", WHOLE)
    place(tmp_path, "restores", "client-b.b-database", WHOLE | {"client": "client-b"})
    before = {path: path.read_bytes() for path in tmp_path.rglob("*.json")}
    code, [line, ended] = shown(tmp_path, capsys)
    assert (code, ended["answer"]) == (0, "passed")
    kept = {"database": MEMBERS, "sha256": SHA256, "time": NOW.isoformat()}
    assert line == {"client": "client-a", "restores": [kept], "damaged": [], "proofs": []}
    assert {path: path.read_bytes() for path in tmp_path.rglob("*.json")} == before


@pytest.mark.parametrize(
    "damaged",
    [
        {},
        WHOLE | {"client": "client-b"},
        WHOLE | {"database": "another"},
        WHOLE | {"sha256": "made up"},
        WHOLE | {"time": "yesterday"},
        WHOLE | {"more": 1},
    ],
)
def test_a_damaged_restore_is_named_and_never_given_as_one(tmp_path, capsys, damaged):
    place(tmp_path, "restores", f"client-a.{MEMBERS}", damaged)
    code, [line, _] = shown(tmp_path, capsys)
    assert (code, line["restores"], line["damaged"]) == (0, [], [MEMBERS])


def test_a_takeovers_proofs_are_printed_without_what_they_compared(tmp_path, capsys):
    proof = {"database": "dbuuid1", "answer": "passed", "reason": ""}
    kept = {"proofs": [proof | {"backup": {"key": "made-up"}, "tables": {"public.a": 1}}]}
    place(tmp_path, "take-overs", "client-a.appuuid1", kept)
    code, [line, _] = shown(tmp_path, capsys, "--app", "appuuid1")
    assert (code, line["proofs"]) == (0, [proof])


@pytest.mark.parametrize("kept", [{}, {"proofs": [{"database": "dbuuid1"}]}, {"proofs": "x"}])
def test_a_takeover_whose_proofs_cant_be_read_is_couldnt_check(tmp_path, capsys, kept):
    place(tmp_path, "take-overs", "client-a.appuuid1", kept)
    code, [ended] = shown(tmp_path, capsys, "--app", "appuuid1")
    assert (code, ended["answer"]) == (3, "couldn't check")


def test_restores_that_cant_be_listed_or_a_bad_name_are_couldnt_check(tmp_path, capsys):
    (tmp_path / "restores").write_text("not a folder")
    assert shown(tmp_path, capsys)[0] == 3
    assert shown(tmp_path, capsys, "--app", "../x")[0] == 3
