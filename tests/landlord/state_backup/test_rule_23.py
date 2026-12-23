"""Rule 23, the state copy's part: no secret is in a copy, wherever it sits, and none is in a log
line. What a buckets file's `credential` line points to is left out even under a name of the
landlord's own records."""

import os

import pytest

from tests.landlord.backups.conftest import made_up_r2_credential, place
from tests.landlord.conftest import log_lines

UNSEEN = "a secret's file can't be looked at"


def _everything_in(copying):
    return b"".join(
        body for objects in copying.storage.buckets.values() for body in objects.values()
    )


def test_rule_23_no_placed_secret_is_copied_wherever_it_sits(copying, capfd):
    state = copying.folder / "state"
    placed = {}
    for name in ("coolify-token", "client-a-credential", "created/heartbeat-address", "dumps/one"):
        path = state / name
        path.parent.mkdir(exist_ok=True)
        placed[name] = made_up_r2_credential()[1]
        place(path, placed[name])
    key = copying.copied()
    everything, said = _everything_in(copying), capfd.readouterr().out
    for value in (*placed.values(), *copying.credential.split(":")):
        assert value.encode() not in everything
        assert value not in said
    for pair in copying.backing.credentials.values():
        assert pair[1].encode() not in everything
    assert "state/created/client-a.a-database.json" in copying.held(key)


def _point_to(copying, placed, path):
    """Has the buckets file name `path` where it named `placed`."""
    text = copying.buckets.read_text()
    copying.buckets.write_text(text.replace(str(copying.folder / placed), str(path)))


@pytest.mark.parametrize("placed", ["r2-client-b", "r2-landlord"])
@pytest.mark.parametrize("linked", [False, True])
def test_rule_23_a_credential_under_a_records_name_is_left_out(copying, linked, placed):
    secret = ":".join(made_up_r2_credential())
    record = copying.folder / "state" / "created" / "made-up.json"
    place(record, secret)
    pointed_to = record
    if linked:
        # The same file by another name: the buckets file gives that one.
        pointed_to = copying.folder / "made-up-link"
        os.link(record, pointed_to)
    _point_to(copying, placed, pointed_to)
    held = copying.held()
    assert "state/created/made-up.json" not in held
    assert secret.encode() not in b"".join(held.values())


def test_rule_23_a_credential_that_cant_be_looked_at_is_logged_and_left_out(
    copying, monkeypatch, capsys
):
    secret = ":".join(made_up_r2_credential())
    record = copying.folder / "state" / "created" / "made-up.json"
    place(record, secret)
    _point_to(copying, "r2-client-b", record)
    looks = os.stat

    def refused(path, *given, **named):
        if path == record:
            raise PermissionError(f"made up, and quoting {secret}")
        return looks(path, *given, **named)

    monkeypatch.setattr("sds.landlord.state_files.os.stat", refused)
    held = copying.held()
    captured = capsys.readouterr()
    [line] = [line for line in log_lines(captured) if line["event"] == UNSEEN]
    assert (line["file"], line["error"]) == (str(record), "PermissionError")
    assert secret not in captured.out + captured.err
    assert "state/created/made-up.json" not in held


def test_rule_23_a_credential_that_isnt_there_is_not_logged(copying, capsys):
    (copying.folder / "r2-client-b").unlink()
    copying.copy()
    assert UNSEEN not in {line["event"] for line in log_lines(capsys.readouterr())}


def test_rule_23_a_placed_file_the_settings_name_is_left_out(copying):
    path = next(iter(copying.copies.files.secrets))
    place(path, "made-up-token")
    assert str(path.relative_to(copying.folder)) not in copying.held()


def test_rule_23_the_hashes_are_copied_and_no_credential_is(copying):
    held = copying.held()
    assert held["hashes.json"] == (copying.folder / "hashes.json").read_bytes()
    for credential in copying.running.credentials.values():
        assert credential.encode() not in b"".join(held.values())
