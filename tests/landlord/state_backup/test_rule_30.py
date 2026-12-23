"""Rule 30, the restore's part: what comes back from the bucket is checked whole before anything is
put in place. A changed archive, a manifest of another shape, or a path outside the folder is
refused, and the folder is left as it was."""

import hashlib
import io
import json
import tarfile

import pytest

from sds.checks.result import Answer
from tests.landlord.state_backup.conftest import manifest_of, names_in


def _archive(files, kind=tarfile.REGTYPE):
    made = io.BytesIO()
    with tarfile.open(fileobj=made, mode="w") as tar:
        for path, data in files:
            entry = tarfile.TarInfo(path)
            entry.type = kind
            entry.linkname = "" if kind == tarfile.REGTYPE else "/etc/hostname"
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    return made.getvalue()


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _store(copying, archive, held, changed=None):
    """Stores `archive` with a manifest that names `held`, and gives its key."""
    key = "landlord-state/20261215T200000Z.made-up.dump"
    listed = [{"path": p, "size": len(d), "sha256": _sha256(d)} for p, d in held]
    manifest = {"size": len(archive), "sha256": _sha256(archive), "files": listed}
    manifest |= changed or {}
    copying.objects.update({key: archive, manifest_of(key): json.dumps(manifest).encode()})
    return key


GOOD = [("clients.toml", b"made up"), ("state/created/one.json", b"{}")]


def test_rule_30_a_good_copy_made_so_is_restored(copying, into):
    found = copying.restore(_store(copying, _archive(GOOD), GOOD), into)
    assert found.answer is Answer.PASSED
    assert names_in(into) == ["clients.toml", "state", "state/created", "state/created/one.json"]


@pytest.mark.parametrize("at", [0, 600, -1])
def test_rule_30_a_changed_archive_is_refused_with_nothing_put_in_place(copying, into, at):
    key = copying.copied()
    changed = bytearray(copying.objects[key])
    changed[at] ^= 1
    copying.objects[key] = bytes(changed)
    found = copying.restore(key, into)
    assert found.answer is Answer.FAILED and "isn't the one its manifest names" in found.reason
    assert names_in(into) == []


@pytest.mark.parametrize(
    "path",
    ["/etc/made-up", "../made-up", "state/../../made-up", "state//made-up", "./made-up", ".."],
)
def test_rule_30_a_path_outside_the_folder_is_refused(copying, into, path):
    files = [*GOOD, (path, b"made up")]
    found = copying.restore(_store(copying, _archive(files), files), into)
    assert found.answer is Answer.FAILED and "outside the folder" in found.reason
    assert names_in(into) == []
    assert not (into.parent / "made-up").exists()


@pytest.mark.parametrize(
    ("archived", "listed"),
    [
        (GOOD, GOOD[:1]),
        (GOOD[:1], GOOD),
        ([GOOD[0], (GOOD[1][0], b"[]")], GOOD),
        ([GOOD[0], GOOD[0], GOOD[1]], GOOD),
        ([(GOOD[0][0], b"longer than it"), GOOD[1]], GOOD),
        ([("other.toml", GOOD[0][1]), GOOD[1]], GOOD),
    ],
)
def test_rule_30_an_archive_of_other_files_than_its_manifests_is_refused(
    copying, into, archived, listed
):
    found = copying.restore(_store(copying, _archive(archived), listed), into)
    assert found.answer is Answer.FAILED
    assert names_in(into) == []


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.DIRTYPE])
def test_rule_30_an_entry_that_isnt_a_plain_file_is_refused(copying, into, kind):
    files = [("clients.toml", b"")]
    found = copying.restore(_store(copying, _archive(files, kind), files), into)
    assert found.answer is Answer.FAILED
    assert names_in(into) == []


def test_rule_30_an_archive_that_isnt_a_tar_is_refused(copying, into):
    found = copying.restore(_store(copying, b"made up" * 200, GOOD), into)
    assert found.answer is Answer.FAILED
    assert names_in(into) == []


ONE = {"path": "clients.toml", "size": 0, "sha256": _sha256(b"")}


@pytest.mark.parametrize(
    "changed",
    [
        {"size": 0},
        {"size": True},
        {"size": 2**40},
        {"sha256": "made up"},
        {"files": []},
        {"files": {}},
        {"files": [ONE, ONE]},
        {"files": [ONE | {"size": -1}]},
        {"files": [ONE | {"path": 1}]},
        {"files": [ONE | {"mode": 0o777}]},
        {"other": "made up"},
    ],
)
def test_rule_30_a_manifest_of_another_shape_is_couldnt_check(copying, into, changed):
    found = copying.restore(_store(copying, _archive(GOOD), GOOD, changed), into)
    assert found.answer is Answer.COULDNT_CHECK
    assert "manifest" in found.reason
    assert names_in(into) == []


def test_rule_30_a_copy_with_no_manifest_or_no_archive_is_couldnt_check(copying, into):
    key = copying.copied()
    manifest = copying.objects.pop(manifest_of(key))
    assert copying.restore(key, into).answer is Answer.COULDNT_CHECK
    copying.objects[manifest_of(key)] = manifest
    del copying.objects[key]
    assert copying.restore(key, into).answer is Answer.COULDNT_CHECK
    assert names_in(into) == []
