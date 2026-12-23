"""Rule 21, the state copy's part: one good copy each night, made late rather than never, and a
night missed is reported, across a restart too. Clients' asks go on. A restore that's stopped leaves
nothing, so it can be run again."""

import json
from datetime import timedelta

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.landlord import restore_state as restoring
from sds.landlord.backup_turns import LOCK
from sds.landlord.heartbeat import Heartbeat
from sds.landlord.readiness import readiness_of
from sds.landlord.state_copy import COPY_EVERY_S, MOST_AGE, StateFailed
from sds.landlord.state_files import COPIED
from sds.landlord.vendors import VendorFailed
from tests.landlord.backups.conftest import backup_body, place
from tests.landlord.conftest import FakeSender, log_lines, outbound
from tests.landlord.state_backup.conftest import names_in, passed

DAY = 24 * 3600


def test_rule_21_each_night_has_one_copy_and_a_restart_makes_no_second(copying):
    copying.copies.copy_when_due()
    copying.copies.copy_when_due()
    copying.restart().copy_when_due()
    assert len(copying.archives) == 1
    copying.clock.move(DAY)
    copying.restart().copy_when_due()
    copying.copies.copy_when_due()
    assert len(copying.archives) == 2


def test_rule_21_two_copies_in_one_night_are_both_whole(copying, into):
    first = copying.copied()
    copying.copy()
    [second] = [key for key in copying.archives if key != first]
    for key in (first, second):
        (into / key[-10:]).mkdir()
        assert passed(copying.restore(key, into / key[-10:]))


def test_rule_21_a_copy_that_fails_is_tried_again_at_the_next_pass(copying):
    copying.storage.failing.add("put")
    with pytest.raises(VendorFailed):
        copying.copies.copy_when_due()
    found = copying.copies.look()
    assert found.answer is Answer.FAILED and "R2 answered 500" in found.reason
    copying.storage.failing.clear()
    copying.copies.copy_when_due()
    assert passed(copying.copies.look())


def test_rule_21_a_copy_whose_manifest_isnt_stored_isnt_a_good_one(copying, monkeypatch):
    put = copying.storage.put

    def no_manifest(bucket, credential, key, body):
        if key.endswith(".manifest.json"):
            raise VendorFailed("made up")
        put(bucket, credential, key, body)

    monkeypatch.setattr(copying.storage, "put", no_manifest)
    with pytest.raises(VendorFailed):
        copying.copies.copy_when_due()
    assert copying.restart().look().answer is Answer.COULDNT_CHECK


def test_rule_21_a_night_missed_across_a_restart_is_reported_and_asks_go_on(copying, monkeypatch):
    copying.copies.copy_when_due()
    copying.storage.failing.add("put")
    copying.clock.move(MOST_AGE.total_seconds())
    assert passed(copying.restart().look())
    copying.clock.move(1)
    again = copying.restart()
    found = again.look()
    assert found.answer is Answer.FAILED
    assert "2026-12-15T20:00:00" in found.reason
    landlord = copying.running.served
    monkeypatch.setattr(landlord.state_copies, "look", again.look)
    whole = readiness_of(landlord).whole
    assert whole.answer is Answer.FAILED and found.reason in whole.reason
    place(copying.folder / "beats", "https://healthchecks.example.test/ping/made-up")
    sender = FakeSender(Reply(200, b"OK"))
    Heartbeat(PlacedFile(copying.folder / "beats"), outbound(sender)).beat(whole)
    assert [each.url for each in sender.sent] == [
        "https://healthchecks.example.test/ping/made-up/fail"
    ]
    status, body = copying.running.ask("/health/ready", None, method="GET", credential="")
    assert (status, json.loads(body)["state_backup"]) == (503, "failed")
    assert copying.running.ask(GITHUB_TOKEN_PATH, {"resource": "a-web"})[0] == 200


def test_rule_21_a_note_that_cant_be_read_is_logged_and_the_copy_is_made_again(copying, capsys):
    copying.copies.copy_when_due()
    (copying.folder / "state" / COPIED).write_text("made up")
    capsys.readouterr()
    copying.copies.copy_when_due()
    lines = {line["event"]: line for line in log_lines(capsys.readouterr())}
    assert lines["the landlord's state is copied again"]["reason"] == "its note doesn't give a time"
    assert len(copying.archives) == 2 and passed(copying.copies.look())


def test_rule_21_a_bucket_that_cant_be_read_is_logged_while_the_last_copy_answers(copying, capsys):
    copying.copies.copy_when_due()
    copying.buckets.write_text("made up")
    capsys.readouterr()
    assert passed(copying.copies.look())
    [line] = log_lines(capsys.readouterr())
    assert line["event"] == "the landlord's bucket can't be read"
    assert line["reason"] == "the buckets file can't be read: TOMLDecodeError"


def test_rule_21_a_night_and_its_retries_pass_before_the_age_is_reported():
    assert MOST_AGE > timedelta(days=1, seconds=2 * COPY_EVERY_S)


def test_rule_21_the_copy_and_a_clients_backup_take_turns(copying, monkeypatch):
    monkeypatch.setattr("sds.landlord.backup_turns.WAIT_SECONDS", 0.01)
    with copying.running.launches.lock(LOCK), pytest.raises(StateFailed, match="another backup"):
        copying.copy()
    assert copying.storage.calls == []
    held = []
    put = copying.storage.put

    def asks_meanwhile(bucket, credential, key, body):
        if not held:
            held.append(None)
            held[0] = copying.running.ask("/v1/backup", backup_body())[0]
        put(bucket, credential, key, body)

    monkeypatch.setattr(copying.storage, "put", asks_meanwhile)
    copying.copy()
    assert held == [503]


@pytest.mark.parametrize("stops", ["write", "place"])
def test_rule_21_a_restore_stopped_partway_leaves_nothing_and_runs_again(
    copying, into, monkeypatch, stops
):
    key = copying.copied()
    with monkeypatch.context() as broken:
        if stops == "write":
            broken.setattr(restoring.os, "fsync", _fails_after(2, restoring.os.fsync))
        else:
            broken.setattr(restoring.os, "rename", _fails_after(2, restoring.os.rename))
        assert copying.restore(key, into).answer is Answer.COULDNT_CHECK
    assert names_in(into) == []
    assert passed(copying.restore(key, into))


def _fails_after(times, call):
    made = []

    def broken(*given, **named):
        made.append(1)
        if len(made) > times:
            raise OSError("made up")
        return call(*given, **named)

    return broken


def test_rule_21_the_hashes_are_put_in_place_last_so_a_restore_cut_off_answers_no_ask(
    copying, into, monkeypatch
):
    key, placed = copying.copied(), []
    rename = restoring.os.rename
    monkeypatch.setattr(
        restoring.os, "rename", lambda old, new: placed.append(new.name) or rename(old, new)
    )
    assert passed(copying.restore(key, into))
    assert placed[-1] == "hashes.json" and len(placed) == 4


def test_rule_21_a_second_restore_is_refused_and_changes_nothing(copying, into, capsys):
    key = copying.copied()
    copying.restore(key, into)
    before = {each: (into / each).stat().st_mtime_ns for each in names_in(into)}
    found = copying.restore(key, into)
    assert found.answer is Answer.FAILED and "isn't empty" in found.reason
    assert {each: (into / each).stat().st_mtime_ns for each in names_in(into)} == before
    assert log_lines(capsys.readouterr())
