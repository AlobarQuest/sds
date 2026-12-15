"""The placed file: read anew at each ask, the value byte for byte, or why it couldn't be read.

The landlord places the instance's credential as a read-only file that only the process's user can
read (D-168). `PlacedFile` checks the opened file, not the path, and gives the value, not there, or
couldn't check with a reason.
"""

import os

import pytest

from sds.identity_and_secrets.landlord_replies import read_credential
from sds.identity_and_secrets.placed_file import LARGEST_FILE, PlacedFile
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.placed_file.conftest import ROTATED, VALUE, Place


def couldnt_check(placed: PlacedFile, *named: str) -> None:
    answer = placed.read()
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert all(word in answer.reason for word in named), answer.reason


def test_a_good_file_gives_its_value(place: Place):
    path = place()
    answer = PlacedFile(path).read()
    assert answer.answer is Read.THE_VALUE
    assert answer.value == SecretValue(VALUE)
    assert answer.reason == ""


def test_read_credential_gives_a_good_files_value(place: Place):
    assert read_credential(PlacedFile(place())) == SecretValue(VALUE)


def test_a_missing_file_is_not_there(place: Place):
    path = place().parent / "missing"
    answer = PlacedFile(path).read()
    assert answer.answer is Read.NOT_THERE
    assert answer.value is None
    assert read_credential(PlacedFile(path)) == "the landlord credential isn't there"


def test_a_missing_directory_is_not_there(tmp_path):
    assert PlacedFile(tmp_path / "missing" / "credential").read().answer is Read.NOT_THERE


def test_a_symlink_to_a_good_file_couldnt_be_checked(place: Place):
    link = place().parent / "link"
    link.symlink_to(place(name="target"))
    couldnt_check(PlacedFile(link), "symlink")


def test_a_symlink_to_nothing_couldnt_be_checked(place: Place):
    link = place().parent / "dangling"
    link.symlink_to(link.parent / "missing")
    couldnt_check(PlacedFile(link), "symlink")


def test_a_directory_couldnt_be_checked(place: Place):
    directory = place().parent / "a-directory"
    directory.mkdir(mode=0o500)
    couldnt_check(PlacedFile(directory), "regular file")


def test_a_pipe_couldnt_be_checked_and_the_read_doesnt_wait(place: Place):
    pipe = place().parent / "a-pipe"
    os.mkfifo(pipe, 0o400)
    couldnt_check(PlacedFile(pipe), "regular file")


@pytest.mark.parametrize(
    ("mode", "named"),
    [
        (0o600, "write"),
        (0o644, "write"),
        (0o440, "group or others"),
        (0o404, "group or others"),
        (0o410, "group or others"),
        (0o401, "group or others"),
    ],
)
def test_a_file_any_other_can_read_or_anyone_can_write_couldnt_be_checked(
    place: Place, mode: int, named: str
):
    couldnt_check(PlacedFile(place(mode=mode)), named)


def test_a_file_another_user_owns_couldnt_be_checked(place: Place, monkeypatch):
    path = place()
    another = os.geteuid() + 1
    monkeypatch.setattr(os, "geteuid", lambda: another)
    couldnt_check(PlacedFile(path), "owned")


def test_a_file_that_cant_be_opened_couldnt_be_checked(place: Place):
    path = place(mode=0o000)
    if os.access(path, os.R_OK):
        pytest.skip("this user reads any file, so none is refused it")
    couldnt_check(PlacedFile(path), "PermissionError")


def test_an_empty_file_couldnt_be_checked(place: Place):
    couldnt_check(PlacedFile(place(content=b"")), "empty")


def test_a_file_at_the_cap_is_read(place: Place):
    content = "x" * LARGEST_FILE
    answer = PlacedFile(place(content=content)).read()
    assert answer.answer is Read.THE_VALUE
    assert answer.value == SecretValue(content)


def test_a_file_over_the_cap_couldnt_be_checked(place: Place):
    couldnt_check(PlacedFile(place(content="x" * (LARGEST_FILE + 1))), "larger")


def test_a_file_far_over_the_cap_couldnt_be_checked(place: Place):
    couldnt_check(PlacedFile(place(content="x" * (LARGEST_FILE * 10))), "larger")


def test_a_file_not_of_utf8_couldnt_be_checked(place: Place):
    couldnt_check(PlacedFile(place(content=VALUE.encode() + b"\xff\xfe")), "UTF-8")


def test_a_rotated_value_is_read_anew(place: Place):
    path = place()
    placed = PlacedFile(path)
    assert placed.read().value == SecretValue(VALUE)
    path.chmod(0o600)
    path.write_text(ROTATED)
    path.chmod(0o400)
    assert placed.read().value == SecretValue(ROTATED)
    assert read_credential(placed) == SecretValue(ROTATED)


def test_a_file_placed_after_a_read_found_none_is_read(place: Place):
    directory = place().parent
    placed = PlacedFile(directory / "later")
    assert placed.read().answer is Read.NOT_THERE
    place(name="later")
    assert placed.read().value == SecretValue(VALUE)


def test_a_file_removed_after_a_read_is_not_there(place: Place):
    path = place()
    placed = PlacedFile(path)
    assert placed.read().answer is Read.THE_VALUE
    path.unlink()
    assert placed.read().answer is Read.NOT_THERE


def test_no_descriptor_is_left_open(place: Place):
    path = place()
    before = len(os.listdir("/proc/self/fd")) if os.path.isdir("/proc/self/fd") else None
    if before is None:
        pytest.skip("this system doesn't list a process's open files")
    for placed in (
        PlacedFile(path),
        PlacedFile(path.parent),
        PlacedFile(place(content=b"", name="empty")),
    ):
        placed.read()
    assert len(os.listdir("/proc/self/fd")) == before


@pytest.mark.parametrize(
    "content",
    [VALUE + "\n", VALUE + "\r\n", " " + VALUE, VALUE + "\t"],
    ids=["newline", "carriage-return", "leading-space", "tab"],
)
def test_a_value_with_space_around_it_couldnt_be_checked_and_isnt_trimmed(
    place: Place, content: str
):
    placed = PlacedFile(place(content=content))
    answer = placed.read()
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == "the placed file has space around its value"
    assert read_credential(placed) == "the landlord credential couldn't be read"


def test_a_file_of_only_space_couldnt_be_checked(place: Place):
    couldnt_check(PlacedFile(place(content="\n")), "space around")
