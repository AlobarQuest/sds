"""A journal's record is on disk before it's in place, and in place on disk before the write is
answered: the file is flushed before the rename, and its folder after it."""

import os
import stat

import pytest

from sds.landlord.journal import Journal, JournalError


@pytest.fixture
def steps(monkeypatch):
    """Each flush to disk and each rename, in order: a flush by what was flushed."""
    done = []
    fsync, replace = os.fsync, os.replace

    def flushed(descriptor):
        kind = "folder" if stat.S_ISDIR(os.fstat(descriptor).st_mode) else "file"
        done.append((kind, os.fstat(descriptor).st_ino, os.fstat(descriptor).st_size))
        fsync(descriptor)

    def renamed(old, new):
        done.append(("rename", os.stat(old).st_ino, os.stat(old).st_size))
        replace(old, new)

    monkeypatch.setattr(os, "fsync", flushed)
    monkeypatch.setattr(os, "replace", renamed)
    return done


def test_a_record_is_flushed_whole_before_the_rename_and_its_folder_after(tmp_path, steps):
    Journal(tmp_path).write("launch-x", {"steps": {}})
    file = (tmp_path / "launch-x.json").stat()
    assert steps[0] == ("file", file.st_ino, file.st_size)
    assert steps[1] == ("rename", file.st_ino, file.st_size)
    assert [each[:2] for each in steps[2:]] == [("folder", tmp_path.stat().st_ino)]


def test_a_new_folder_is_on_disk_before_the_first_record_in_it(tmp_path, steps):
    Journal(tmp_path).write_restart("client-a", "ask-1", "a-web", started=True)
    inside = (tmp_path / "restarts").stat().st_ino
    assert steps[0][:2] == ("folder", tmp_path.stat().st_ino)
    assert steps[-1][:2] == ("folder", inside)


def test_a_folder_left_unflushed_by_a_write_that_failed_is_flushed_by_the_next(tmp_path, steps):
    (tmp_path / "restarts").mkdir()
    Journal(tmp_path).write_restart("client-a", "ask-1", "a-web", started=True)
    assert steps[0][:2] == ("folder", tmp_path.stat().st_ino)


@pytest.mark.parametrize("failing", ["file", "folder"])
def test_a_flush_that_fails_is_a_record_that_cant_be_written(tmp_path, monkeypatch, failing):
    def fsync(descriptor):
        if (failing == "folder") == stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError("made up")

    monkeypatch.setattr(os, "fsync", fsync)
    with pytest.raises(JournalError):
        Journal(tmp_path).write("launch-x", {"steps": {}})
    assert [each.name for each in tmp_path.iterdir() if each.name.startswith(".")] == []
