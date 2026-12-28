"""The check that runs inside a built image: its user can't write the installed code. Here it reads
a made-up image's folders, as the user that runs the tests."""

import os

import pytest

from sds.checks import image_code_check
from sds.checks.image_code_check import MOST_NAMED, check_image_code, main
from sds.checks.result import Answer
from sds.checks.run_check import run_check

USER = 10001


@pytest.fixture
def image(tmp_path):
    """A folder of code no user can write, under one no user can write."""
    code = tmp_path / "image" / "app"
    (code / "lib").mkdir(parents=True)
    for name in ("lib/one.py", "lib/two.py"):
        (code / name).write_text("made up")
        (code / name).chmod(0o444)
    (code / "null").symlink_to(os.devnull)
    folders = (code / "lib", code, code.parent)
    for folder in folders:
        folder.chmod(0o555)
    yield code
    for folder in reversed(folders):
        folder.chmod(0o755)


@pytest.fixture
def checked(image, monkeypatch):
    """The check of the made-up image. The folders above it are the test run's own, so only the
    first of them is the image's."""
    access = os.access
    above = set(image.parent.parents)
    monkeypatch.setattr(os, "access", lambda path, mode: path not in above and access(path, mode))
    return lambda user=USER: run_check("made up", lambda: check_image_code((image,), user))


def test_code_the_user_cant_write_passes(checked):
    result = checked()
    assert result.answer is Answer.PASSED, result.reason


@pytest.mark.parametrize("path", ["lib/one.py", "lib", ".", ".."])
def test_a_file_a_folder_or_one_above_that_the_user_can_write_fails(checked, image, path):
    (image / path).chmod(0o755)
    result = checked()
    assert result.answer is Answer.FAILED
    assert f"{os.path.normpath(image / path)} can be written" in result.reason


def test_code_the_user_owns_fails_though_its_mode_lets_no_one_write(checked, image):
    result = checked(user=(image / "lib").stat().st_uid)
    assert result.answer is Answer.FAILED
    assert f"{image / 'lib' / 'one.py'} can be written" in result.reason


def test_a_link_to_a_file_the_user_can_write_fails(checked, image, tmp_path):
    (tmp_path / "elsewhere.py").write_text("made up")
    image.chmod(0o755)
    (image / "linked.py").symlink_to(tmp_path / "elsewhere.py")
    image.chmod(0o555)
    result = checked()
    assert result.answer is Answer.FAILED and "linked.py" in result.reason


def test_a_link_to_a_file_in_a_folder_the_user_can_write_fails(checked, image, tmp_path):
    (tmp_path / "open").mkdir()
    (tmp_path / "open" / "elsewhere.py").write_text("made up")
    (tmp_path / "open" / "elsewhere.py").chmod(0o444)
    image.chmod(0o755)
    (image / "linked.py").symlink_to(tmp_path / "open" / "elsewhere.py")
    image.chmod(0o555)
    result = checked()
    assert result.answer is Answer.FAILED and "linked.py" in result.reason


@pytest.fixture
def linked(image, tmp_path):
    """A folder outside the code that no user can write, which a link in the code leads to."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "three.py").write_text("made up")
    (outside / "three.py").chmod(0o444)
    # A link back, which mustn't be followed for ever.
    (outside / "back").symlink_to(outside)
    image.chmod(0o755)
    (image / "linked").symlink_to(outside)
    image.chmod(0o555)
    outside.chmod(0o555)
    yield outside
    outside.chmod(0o755)


def test_what_a_linked_folder_holds_is_looked_at_too(checked, linked):
    assert checked().answer is Answer.PASSED

    (linked / "three.py").chmod(0o644)
    result = checked()
    assert result.answer is Answer.FAILED
    assert f"{linked / 'three.py'} can be written" in result.reason


def test_a_folder_closed_to_the_user_holds_nothing_it_can_write(checked, linked):
    linked.chmod(0o000)
    assert checked().answer is Answer.PASSED


@pytest.mark.parametrize("ends", ["at a file", "nowhere"])
def test_a_link_through_a_folder_the_user_can_write_fails(checked, image, tmp_path, ends):
    """The user can put another link in the middle one's place, or make what it leads to."""
    middle, end = tmp_path / "open", tmp_path / "closed"
    middle.mkdir()
    end.mkdir()
    if ends == "at a file":
        (end / "elsewhere.py").write_text("made up")
        (end / "elsewhere.py").chmod(0o444)
    (middle / "between.py").symlink_to(end / "elsewhere.py")
    image.chmod(0o755)
    (image / "linked.py").symlink_to("../../open/between.py")
    image.chmod(0o555)
    end.chmod(0o555)
    through = checked()
    middle.chmod(0o555)
    closed = checked()
    end.chmod(0o755)

    assert through.answer is Answer.FAILED and "linked.py" in through.reason
    assert closed.answer is Answer.PASSED


def test_a_link_that_leads_to_itself_is_couldnt_check(checked, image):
    image.chmod(0o755)
    (image / "round.py").symlink_to("round.py")
    image.chmod(0o555)
    assert checked().answer is Answer.COULDNT_CHECK


def test_root_fails_whatever_the_code_says(checked):
    assert checked(user=0).answer is Answer.FAILED


def test_many_are_counted_and_the_first_named(checked, image):
    (image / "lib").chmod(0o755)
    for number in range(MOST_NAMED + 5):
        (image / "lib" / f"made{number}.py").write_text("made up")
    assert checked().reason.endswith("and 6 more")


def test_what_cant_be_looked_at_is_couldnt_check(checked, image, monkeypatch, tmp_path):
    missing = run_check("made up", lambda: check_image_code((image, tmp_path / "none"), USER))
    assert missing.answer is Answer.COULDNT_CHECK

    (image / "lib").chmod(0o111)
    unlisted = checked()
    assert unlisted.answer is Answer.COULDNT_CHECK and "can't be listed" in unlisted.reason
    (image / "lib").chmod(0o555)

    class ReadOnly:
        f_flag = os.ST_RDONLY

    monkeypatch.setattr(os, "statvfs", lambda place: ReadOnly)
    read_only = checked()
    assert read_only.answer is Answer.COULDNT_CHECK and "read-only" in read_only.reason


def test_only_passed_exits_with_0(checked, image, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(os, "geteuid", lambda: USER)
    monkeypatch.setattr(image_code_check, "CODE", (image,))
    assert main() == 0
    image.chmod(0o755)
    assert main() == 1
    monkeypatch.setattr(image_code_check, "CODE", (tmp_path / "none",))
    assert main() == 3
    assert "passed" in capsys.readouterr().out
