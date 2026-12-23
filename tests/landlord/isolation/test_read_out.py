"""One client's read-out is held to caps on the bytes, the entries, and the time it takes, and its
ignore patterns to linear time, so a second client is answered whatever the first's launch holds."""

import tarfile
import threading
import time
from contextlib import contextmanager
from dataclasses import replace

import pytest

from sds.identity_and_secrets.landlord_launch_read import READ_PATH
from sds.landlord import launch_read
from sds.landlord.reaper import reap
from tests.landlord.conftest import log_lines, started
from tests.landlord.isolation.conftest import answered_soon, start_for_b


def reason_of_the_read(landlord, launch, capfd):
    """Why the read of `launch` is couldn't check."""
    capfd.readouterr()
    assert landlord.ask(READ_PATH, {"launch": launch}) == (503, b"")
    [line] = log_lines(capfd.readouterr())
    return line["reason"]


def capped(landlord, **caps):
    settings = landlord.launches.settings
    read_caps = replace(settings.read_caps, **caps)
    landlord.launches.settings = replace(settings, read_caps=read_caps)


class _HeaderAlone:
    """A tar that declares one file of `size` bytes and fails the test if any of them is read."""

    def __init__(self, size, path="work/large.bin"):
        member = tarfile.TarInfo(path)
        member.size = size
        self._left = member.tobuf(tarfile.GNU_FORMAT)

    def read(self, size=-1):
        assert self._left, "the file's content was read"
        given, self._left = self._left[:size], self._left[size:]
        return given.ljust(size, b"\0") if len(given) < size else given


def test_a_file_past_the_cap_on_bytes_is_couldnt_check_before_its_content_is_read(
    landlord, docker, capfd
):
    launch = started(landlord)

    @contextmanager
    def archive(name, folder):
        yield _HeaderAlone(landlord.launches.settings.read_caps.most_bytes + 1)

    docker.archive = archive
    assert "bytes in all" in reason_of_the_read(landlord, launch, capfd)
    assert start_for_b(landlord) == 200


def test_files_past_the_cap_on_bytes_together_are_couldnt_check(landlord, docker, capfd):
    launch = started(landlord)
    capped(landlord, most_bytes=1500)
    for name in ("one", "two"):
        (docker.containers_[launch].root / f"work/{name}.log").write_bytes(b"x" * 1000)
    assert "more than 1500 bytes in all" in reason_of_the_read(landlord, launch, capfd)


@pytest.mark.parametrize("kind", ["file", "folder", "link"])
def test_paths_names_count_against_the_cap_on_bytes(landlord, docker, capfd, kind):
    launch = started(landlord)
    work = docker.containers_[launch].root / "work"
    capped(landlord, most_bytes=3000)
    assert landlord.ask(READ_PATH, {"launch": launch})[0] == 200
    for number in range(20):
        path = work / f"{number:0200}"
        if kind == "file":
            path.write_bytes(b"")
        elif kind == "folder":
            path.mkdir()
        else:
            (work / str(number)).symlink_to("t" * 200)
    assert "more than 3000 bytes in all" in reason_of_the_read(landlord, launch, capfd)


def test_changed_paths_names_count_against_the_answers_cap(landlord, docker, capfd, monkeypatch):
    launch = started(landlord)
    monkeypatch.setattr(launch_read, "MOST_READ_BYTES", 1000)
    work = docker.containers_[launch].root / "work"
    (work / ("a" * 200)).write_bytes(b"x" * 700)
    assert landlord.ask(READ_PATH, {"launch": launch})[0] == 200
    (work / ("b" * 200)).write_bytes(b"")
    assert "more than 1000 bytes" in reason_of_the_read(landlord, launch, capfd)


def test_entries_past_the_cap_are_couldnt_check_folders_among_them(landlord, docker, capfd):
    launch = started(landlord)
    capped(landlord, most_entries=40)
    for number in range(40):
        (docker.containers_[launch].root / f"work/empty-{number}").mkdir()
    assert "more than 40 entries" in reason_of_the_read(landlord, launch, capfd)


def test_a_read_past_its_time_limit_is_couldnt_check(landlord, capfd):
    launch = started(landlord)
    capped(landlord, seconds=0)
    assert "past its time limit" in reason_of_the_read(landlord, launch, capfd)


def test_a_second_client_and_the_reaper_go_on_while_a_read_is_slow(landlord, docker):
    assert start_for_b(landlord, time_limit_s=60) == 200
    [expiring] = docker.containers_
    launch = started(landlord, time_limit_s=600)
    reading, release = threading.Event(), threading.Event()
    archive = docker.archive

    @contextmanager
    def slow(name, folder):
        reading.set()
        release.wait(30)
        with archive(name, folder) as stream:
            yield stream

    docker.archive = slow
    asked = threading.Thread(target=landlord.ask, args=(READ_PATH, {"launch": launch}))
    asked.start()
    assert reading.wait(5)
    landlord.launches.now.move(601)
    assert answered_soon(lambda: reap(landlord.launches)) == [expiring]
    assert answered_soon(lambda: start_for_b(landlord, number=2)) == 200
    release.set()
    asked.join(10)


def test_a_pattern_of_many_stars_never_holds_up_a_second_client(landlord, docker):
    launch = started(landlord)
    work = docker.containers_[launch].root / "work"
    (work / ".gitignore").write_text("*a" * 40 + "b\n" + "[!b]*" * 40 + "b\n")
    (work / ("a" * 200)).write_bytes(b"made up\n")
    asked = threading.Thread(target=landlord.ask, args=(READ_PATH, {"launch": launch}))
    asked.start()
    assert answered_soon(lambda: start_for_b(landlord)) == 200
    asked.join(5)
    assert not asked.is_alive()


@pytest.mark.parametrize("pattern", ["[z-a]", "made-up[", "[[:made-up:]]", "x\\", "a" * 5000])
def test_a_pattern_that_cant_be_read_is_couldnt_check_with_a_reason(
    landlord, docker, capfd, pattern
):
    launch = started(landlord)
    work = docker.containers_[launch].root / "work"
    (work / ".gitignore").write_text(pattern + "\n")
    (work / "new.txt").write_bytes(b"made up\n")
    reason = reason_of_the_read(landlord, launch, capfd)
    assert reason.startswith("a .gitignore in the launch can't be read: ")
    assert pattern not in reason
    assert start_for_b(landlord) == 200


def test_gitignore_files_past_their_cap_together_are_couldnt_check(landlord, docker, capfd):
    launch = started(landlord)
    work = docker.containers_[launch].root / "work"
    for number in range(9):
        (work / f"in-{number}").mkdir()
        (work / f"in-{number}/.gitignore").write_bytes(b"#" * 1_000_000)
    assert "files pass 8388608 bytes" in reason_of_the_read(landlord, launch, capfd)
    assert start_for_b(landlord) == 200


def test_the_time_limit_ends_a_read_inside_a_file_its_passed_over(landlord, docker, capfd):
    launch = started(landlord)
    capped(landlord, seconds=1)
    given = []

    class Slow(_HeaderAlone):
        def read(self, size=-1):
            if self._left:
                return super().read(size)
            given.append(size)
            time.sleep(0.05)
            return b"\0" * size

    @contextmanager
    def archive(name, folder):
        yield Slow(100_000_000, "work/.git/pack")

    docker.archive = archive
    assert "past its time limit" in reason_of_the_read(landlord, launch, capfd)
    assert sum(given) < 100_000_000
