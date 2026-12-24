"""The tool that issues a client's credential (D-126): it writes the value to the file it's given,
for the owner alone, and stores only its SHA-256. It prints nothing secret."""

import json
import stat
import subprocess
import sys

import pytest

from sds.checks.secret_shapes import LANDLORD_CREDENTIAL
from sds.landlord.credentials import hash_of
from sds.landlord.issue_credential import main


def issue(hashes, to, client="client-a"):
    return main(["--hashes", str(hashes), f"--client={client}", "--to", str(to)])


def test_a_credential_is_written_for_the_owner_alone_and_only_its_hash_is_stored(tmp_path, capsys):
    hashes, to = tmp_path / "hashes.json", tmp_path / "credential"
    assert issue(hashes, to) == 0
    credential = to.read_text()
    assert LANDLORD_CREDENTIAL.fullmatch(credential)
    assert stat.S_IMODE(to.stat().st_mode) == 0o600
    assert stat.S_IMODE(hashes.stat().st_mode) == 0o600
    assert json.loads(hashes.read_text()) == {"client-a": hash_of(credential)}
    printed = capsys.readouterr()
    assert credential not in printed.out + printed.err
    assert hash_of(credential) not in printed.out + printed.err


def test_each_credential_is_new(tmp_path):
    hashes = tmp_path / "hashes.json"
    issue(hashes, tmp_path / "one", "client-a")
    issue(hashes, tmp_path / "two", "client-b")
    assert (tmp_path / "one").read_text() != (tmp_path / "two").read_text()
    assert set(json.loads(hashes.read_text())) == {"client-a", "client-b"}


def test_a_file_already_there_is_never_written_over(tmp_path):
    hashes, to = tmp_path / "hashes.json", tmp_path / "credential"
    to.write_text("kept")
    assert issue(hashes, to) != 0
    assert to.read_text() == "kept"
    assert not hashes.exists()


@pytest.mark.parametrize("client", ["Client-A", "", "-a", "a" * 64])
def test_a_client_whose_name_isnt_a_name_is_refused(tmp_path, client):
    to = tmp_path / "credential"
    assert issue(tmp_path / "hashes.json", to, client) != 0
    assert not to.exists()


def test_a_hashes_file_that_cant_be_read_is_left_as_it_is(tmp_path):
    hashes, to = tmp_path / "hashes.json", tmp_path / "credential"
    hashes.write_text("not json")
    assert issue(hashes, to) != 0
    assert hashes.read_text() == "not json"
    assert not to.exists()


def test_it_runs_as_a_module(tmp_path):
    to = tmp_path / "credential"
    ran = subprocess.run(
        [
            sys.executable,
            "-m",
            "sds.landlord.issue_credential",
            "--hashes",
            str(tmp_path / "h"),
            "--client",
            "client-a",
            "--to",
            str(to),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr[-500:]
    assert to.read_text() not in ran.stdout + ran.stderr


def test_a_hash_that_cant_be_stored_leaves_no_credential_behind(tmp_path, capsys):
    to = tmp_path / "credential"
    assert issue(tmp_path / "no-such-directory" / "hashes.json", to) != 0
    assert not to.exists()
    assert "refused" in capsys.readouterr().err


def test_the_hashes_are_read_and_replaced_under_one_lock(tmp_path, monkeypatch):
    import fcntl

    from sds.landlord import issue_credential

    hashes, seen = tmp_path / "hashes.json", []
    real = issue_credential.read_hashes

    def checking(path):
        with open(f"{path}.lock", "a") as other:
            try:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                seen.append("unlocked")
            except BlockingIOError:
                seen.append("locked")
        return real(path)

    issue(hashes, tmp_path / "one")
    monkeypatch.setattr(issue_credential, "read_hashes", checking)
    assert issue(hashes, tmp_path / "two", "client-b") == 0
    assert seen == ["locked"]


@pytest.mark.parametrize("name", ["hashes.json", "hashes.json.lock", "credential-times.json"])
def test_a_credential_isnt_written_where_the_landlord_keeps_its_own(tmp_path, capsys, name):
    hashes = tmp_path / "hashes.json"
    (tmp_path / "beside").symlink_to(tmp_path)
    assert issue(hashes, tmp_path / "beside" / name) != 0
    assert "refused" in capsys.readouterr().err
    assert not hashes.exists()
    assert not (tmp_path / "credential-times.json").exists()
