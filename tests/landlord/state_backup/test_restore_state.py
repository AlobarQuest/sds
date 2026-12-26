"""The landlord's state, copied and put back: a landlord started on what was restored is equal to
the one that was copied, and a create asked again answers with the first resource. And the
restore as a person runs it."""

import json

import pytest

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.landlord_create_database import CREATE_DATABASE_PATH
from sds.landlord import restore_state as command
from sds.landlord.created import read_records
from sds.landlord.credentials import read_hashes
from tests.fakes.docker.conftest import FakeDocker
from tests.landlord.backups.conftest import place
from tests.landlord.conftest import FakeTokens, fake_launches, log_lines, running_landlord
from tests.landlord.creates.conftest import (
    HOSTED_LIST,
    SUBNETS,
    CreatingHosting,
    database_body,
)
from tests.landlord.moves.conftest import move_record, place_move
from tests.landlord.state_backup.conftest import names_in, passed


def _networked(running):
    docker = running.launches.docker
    assert isinstance(docker, FakeDocker)
    docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}


def test_a_landlord_started_on_a_restored_state_is_equal_and_creates_nothing_twice(
    copying, into, monkeypatch
):
    served, hosting = copying.running.served, CreatingHosting()
    copying.running.paths["clients"].write_text(HOSTED_LIST)
    _networked(copying.running)
    object.__setattr__(served, "hosting", hosting)
    first = copying.running.ask(CREATE_DATABASE_PATH, database_body())
    assert first[0] == 200 and len(hosting.created) == 1
    before = dict(served.clients.read().items())
    created = read_records(copying.running.launches.journal).whole
    assert "a-new-database" in created

    assert passed(copying.restore(copying.copied(), into))

    with running_landlord(
        into,
        FakeTokens(),
        hosting,
        launches=fake_launches(into, docker=FakeDocker(copying.folder / "docker")),
        credentials=copying.running.credentials,
    ) as again:
        _networked(again)
        assert dict(again.served.clients.read().items()) == before
        assert read_hashes(into / "hashes.json") == read_hashes(copying.folder / "hashes.json")
        assert read_records(again.launches.journal).whole == created
        assert again.ask(CREATE_DATABASE_PATH, database_body()) == first
        assert len(hosting.created) == 1


def test_a_moves_record_is_put_back_as_it_was(copying, into):
    placed = place_move(copying.folder / "state", move_record("moved"))
    assert passed(copying.restore(copying.copied(), into))
    assert (into / "state" / "moves" / placed.name).read_bytes() == placed.read_bytes()


def test_what_is_restored_is_the_landlords_alone(copying, into):
    copying.restore(copying.copied(), into)
    for name in names_in(into):
        path = into / name
        assert path.stat().st_mode & 0o777 == (0o700 if path.is_dir() else 0o600)


@pytest.mark.parametrize("held", ["a-file", ".hidden"])
def test_a_folder_that_isnt_empty_is_refused_before_anything_is_read(copying, into, held):
    key = copying.copied()
    (into / held).write_text("made up")
    copying.storage.calls.clear()
    found = copying.restore(key, into)
    assert found.answer is Answer.FAILED and "isn't empty" in found.reason
    assert (names_in(into), copying.storage.calls) == ([held], [])


def test_a_folder_that_isnt_there_or_is_a_symlink_is_never_restored_into(copying, into):
    key = copying.copied()
    (into / "real").mkdir()
    (into / "link").symlink_to(into / "real")
    assert copying.restore(key, into / "link").answer is Answer.FAILED
    assert copying.restore(key, into / "none").answer is Answer.COULDNT_CHECK
    assert names_in(into) == ["link", "real"]


def test_something_put_in_the_folder_during_the_download_is_left_and_nothing_is_restored(
    copying, into, monkeypatch
):
    key = copying.copied()
    get_into = copying.storage.get_into

    def meanwhile(*given):
        (into / "hashes.json").write_text("made up")
        get_into(*given)

    monkeypatch.setattr(copying.storage, "get_into", meanwhile)
    assert copying.restore(key, into).answer is Answer.FAILED
    assert names_in(into) == ["hashes.json"]
    assert (into / "hashes.json").read_text() == "made up"


KEY = "landlord-state/20261215T200000Z.made-up.dump"


def _run(folder, credential="credential", **changed):
    given = {
        "host": "made-up-account.r2.cloudflarestorage.com",
        "bucket": "sds-landlords-own",
        "credential": str(folder / credential),
        "backup": KEY,
        "into": str(folder),
    } | changed
    return command.main([each for name, value in given.items() for each in (f"--{name}", value)])


def _said(capsys):
    line = log_lines(capsys.readouterr())[-1]
    assert line["event"] == "restore of the landlord's state ended"
    return line


@pytest.mark.parametrize(
    ("answer", "code"), [(Answer.PASSED, 0), (Answer.FAILED, 1), (Answer.COULDNT_CHECK, 3)]
)
def test_each_answer_has_its_exit_code_and_the_copys_time(
    tmp_path, monkeypatch, capsys, answer, code
):
    place(tmp_path / "credential", f"{'a' * 32}:{'b' * 64}")
    reason = "" if answer is Answer.PASSED else "made-up reason"
    asked = []
    monkeypatch.setattr(
        command,
        "restore_state",
        lambda *given: asked.append(given[1:]) or Result("made up", answer, reason),
    )
    assert _run(tmp_path) == code
    line = _said(capsys)
    assert (line["answer"], line["reason"]) == (answer.value, reason)
    assert line["copied_at"] == "2026-12-15T20:00:00+00:00"
    [(bucket, credential, key, into)] = asked
    assert (bucket, key, into) == ("sds-landlords-own", KEY, tmp_path)
    assert "b" * 64 not in json.dumps(line) + repr(credential)


@pytest.mark.parametrize(
    "changed",
    [
        {"host": "https://made-up.example.test"},
        {"bucket": "Not A Bucket"},
        {"backup": "client-a-record/20261215T200000Z.made-up.dump"},
        {"backup": KEY.replace(".dump", ".manifest.json")},
        {"credential": "relative"},
        {"into": "relative"},
        {"other": "made-up"},
    ],
)
def test_what_isnt_of_its_shape_is_couldnt_check_and_nothing_is_reached(
    tmp_path, monkeypatch, capsys, changed
):
    place(tmp_path / "credential", f"{'a' * 32}:{'b' * 64}")
    monkeypatch.setattr(command, "restore_state", lambda *given: pytest.fail("it was reached"))
    assert _run(tmp_path, **changed) == 3
    assert _said(capsys)["answer"] == "couldn't check"


def test_a_credential_that_isnt_there_is_couldnt_check(tmp_path, capsys):
    assert _run(tmp_path, credential="none") == 3
    assert "isn't there" in _said(capsys)["reason"]
