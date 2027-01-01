"""What goes into a copy of the state is a list the code declares: the client list and its last good
copy, the credential hashes, the buckets file, and the journals. Anything else is left out and
named. A symlink is never followed, and a file replaced meanwhile is a whole old or a whole new
one."""

import json
import os
import threading
from datetime import UTC, datetime

import pytest

from sds.landlord.kept_restores import Restored, keep
from sds.landlord.release_note import RELEASE_NOTE, Note, write_note
from sds.landlord.replace_file import replace_file
from sds.landlord.state_files import MOVES_LOCK, TAKE_OVER_LOCK, StateFailed
from tests.landlord.backups.conftest import backup_body
from tests.landlord.conftest import log_lines
from tests.landlord.moves.conftest import move_record, place_move

LAUNCH = "launch-" + "ab" * 16


def _left_out(capsys):
    [line] = [
        line
        for line in log_lines(capsys.readouterr())
        if line["event"] == "left out of the state's copy"
    ]
    return line["files"]


def test_each_journal_the_list_the_hashes_and_the_buckets_file_go_in(copying):
    journal = copying.running.launches.journal
    journal.write(LAUNCH, {"steps": {}})
    journal.write_restart("client-a", "made-up-ask", "a-web-app", started=True)
    asked = dict.fromkeys(("app", "resource", "command", "commit"), "made-up")
    journal.write_migration("client-a", "made-up-ask", asked, 0)
    journal.write_app_source("client-a", "a-new-app", {"made": "up"})
    journal.write_take_over("client-a", "newappuuid1", {"made": "up"})
    place_move(copying.folder / "state", move_record())
    restored = Restored("client-a", "a-database", "0" * 64, datetime(2026, 12, 15, tzinfo=UTC))
    keep(journal, restored)
    write_note(copying.folder / "state" / RELEASE_NOTE, Note(1, "0" * 40))
    # Which reads the list, and so keeps the last good one.
    assert copying.running.ask("/v1/backup", backup_body())[0] == 200
    journal.write_build_move("client-a", "a-web-app", {"made": "up"})
    held = copying.held()
    assert set(held) == {
        "clients.toml",
        "hashes.json",
        "buckets.toml",
        "state/last-good-clients.toml",
        "state/running-release.json",
        f"state/{LAUNCH}.json",
        "state/created/client-a.a-database.json",
        "state/created/client-b.b-database.json",
        "state/app-sources/client-a.a-new-app.json",
        "state/restarts/client-a.made-up-ask.json",
        f"state/backups/client-a.{backup_body()['ask_id']}.json",
        "state/migrations/client-a.made-up-ask.json",
        "state/take-overs/client-a.newappuuid1.json",
        "state/moves/client-a.newappuuid1.json",
        "state/build-moves/client-a.a-web-app.json",
        "state/restores/client-a.a-database.json",
    }
    assert all(body == (copying.folder / path).read_bytes() for path, body in held.items())


def test_when_each_credential_was_made_goes_in_beside_the_hashes(copying):
    times = copying.folder / "credential-times.json"
    times.write_text("{}")
    held = copying.held()
    assert held["credential-times.json"] == b"{}" and "hashes.json" in held


def test_a_created_record_named_as_an_earlier_version_did_goes_in(copying):
    created = copying.folder / "state" / "created"
    (created / "client-a.a-database.json").rename(created / "a-database.json")
    held = copying.held()
    assert {"state/created/a-database.json", "state/created/client-b.b-database.json"} <= set(held)


def test_the_manifest_gives_the_copys_size_and_hash_and_each_files(copying):
    key = copying.copied()
    manifest, held = copying.manifest(key), copying.held(key)
    assert manifest["size"] == len(copying.objects[key])
    assert {each["path"]: each["size"] for each in manifest["files"]} == {
        path: len(body) for path, body in held.items()
    }


def test_an_unexpected_file_or_folder_is_left_out_and_named(copying, capsys):
    state = copying.folder / "state"
    (state / "notes.txt").write_text("made up")
    (state / TAKE_OVER_LOCK).touch()
    (state / MOVES_LOCK).touch()
    copying.running.launches.journal.build_move_lock("client-a", "a-web-app").close()
    (state / "created" / "Not A Name.json").write_text("{}")
    (state / "restarts").mkdir()
    (state / "restarts" / "no-ask-id.json").write_text("{}")
    (copying.folder / "other").mkdir()
    (copying.folder / "other" / "clients.toml").write_text("made up")
    held = copying.held()
    named = _left_out(capsys)
    for path in (
        "state/notes.txt",
        "state/created/Not A Name.json",
        "state/restarts/no-ask-id.json",
        "other/",
    ):
        assert path in named
        assert path not in held
    # The landlord's own locks and dumps are known, so they aren't named.
    apps = "build-moves/client-a.a-web-app.lock"
    ours = ("clients.lock", "take-over.lock", "moves.lock", "dumps/", "build-moves/", apps)
    assert not {f"state/{each}" for each in ours} & set(named)


def test_a_symlink_is_never_followed(copying, capsys):
    outside = copying.folder / "outside.json"
    outside.write_text('{"made": "up"}')
    (copying.folder / "state" / "created" / "linked.json").symlink_to(outside)
    assert "state/created/linked.json" not in copying.held()
    assert "state/created/linked.json" in _left_out(capsys)


def test_a_journals_folder_that_is_a_symlink_makes_no_good_copy(copying):
    created = copying.folder / "state" / "created"
    created.rename(copying.folder / "moved")
    created.symlink_to(copying.folder / "moved")
    with pytest.raises(StateFailed, match="created"):
        copying.copy()
    assert copying.storage.calls == []


@pytest.mark.parametrize("missing", ["clients.toml", "hashes.json"])
def test_a_state_without_its_list_or_its_hashes_makes_no_good_copy(copying, missing):
    (copying.folder / missing).unlink()
    with pytest.raises(StateFailed, match=missing):
        copying.copy()
    assert copying.storage.calls == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every folder")
def test_a_folder_that_cant_be_listed_makes_no_good_copy(copying):
    created = copying.folder / "state" / "created"
    created.chmod(0)
    try:
        with pytest.raises(StateFailed):
            copying.copy()
    finally:
        created.chmod(0o700)
    assert copying.storage.calls == []


def test_a_file_replaced_while_the_copy_is_made_is_a_whole_old_or_new_one(copying):
    path = copying.folder / "state" / "created" / "client-a.a-database.json"
    whole = [json.dumps({"made-up": letter * 300_000}).encode() for letter in "ab"]
    replace_file(path, whole[0])
    stop = threading.Event()

    def replaces():
        while not stop.is_set():
            for each in whole:
                replace_file(path, each)

    replacing = threading.Thread(target=replaces)
    replacing.start()
    try:
        for _ in range(10):
            assert copying.held()["state/created/client-a.a-database.json"] in whole
    finally:
        stop.set()
        replacing.join()


def test_a_record_removed_while_the_copy_is_made_is_left_out(copying, monkeypatch):
    gone = copying.folder / "state" / "created" / "client-a.a-database.json"
    opens = os.open

    def removed_first(path, *given, **named):
        if path == gone.name:
            gone.unlink(missing_ok=True)
        return opens(path, *given, **named)

    monkeypatch.setattr("sds.landlord.state_files.os.open", removed_first)
    held = copying.held()
    assert "state/created/client-a.a-database.json" not in held
    assert "state/created/client-b.b-database.json" in held
