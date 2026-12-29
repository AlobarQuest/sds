"""The client names check: no code, image, or deploy kit names a client."""

from pathlib import Path

import pytest

from sds.checks.client_names_check import LIST, SETTINGS, check_client_names
from sds.checks.result import Answer
from sds.checks.run_check import run_check

ROOT = Path(__file__).parents[2]
LISTED = 'names = ["testclient", "ProtoClient"]\n'


@pytest.fixture
def write(tmp_path):
    """Writes a file into a small tree that passes, whose list and settings file each hold a name.
    Gives the tree's root."""

    def write(path, text):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
        return tmp_path

    write(LIST, LISTED)
    write(SETTINGS, 'name = "testclient"\n')
    write("src/sds/made/up.py", "CLIENT = 1\n")
    write("images/made/Dockerfile", "FROM made-up\n")
    write("tests/made/test_up.py", 'CLIENT = "testclient"\n')
    return write


def checked(root):
    return run_check("client names", lambda: check_client_names(root))


def test_this_tree_names_no_client():
    result = checked(ROOT)
    assert result.answer is Answer.PASSED, result.reason


def test_the_list_the_settings_file_and_the_tests_may_name_one(write, tmp_path):
    result = checked(tmp_path)
    assert (result.answer, result.examined) == (Answer.PASSED, "2 files")


@pytest.mark.parametrize(
    ("path", "text", "place"),
    [
        ("src/sds/made/up.py", '"""One.\n\nFor ProtoClient alone."""\n', "src/sds/made/up.py:3 "),
        ("src/sds/made/up.py", "IS_PROTOCLIENT = 1\n", "src/sds/made/up.py:1 "),
        ("images/made/Dockerfile", "FROM made-up-testclient\n", "images/made/Dockerfile:1 "),
        ("deploy/server/kit.py", 'NAME = "TestClient-2"\n', "deploy/server/kit.py:1 "),
        ("deploy/server/other.example.toml", 'name = "testclient"\n', "other.example.toml:1 "),
        ("deploy/testclient/kit.py", "X = 1\n", "the name deploy/testclient/kit.py "),
    ],
)
def test_a_clients_name_in_code_fails_with_its_place(write, path, text, place):
    result = checked(write(path, text))
    assert result.answer is Answer.FAILED
    assert place in result.reason


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("names = [", "isn't valid TOML"),
        ("names = []\n", "with a name in it"),
        ('names = ["a"]\nreal = ["b"]\n', "one list"),
        ('names = ["a", " "]\n', "empty"),
    ],
)
def test_a_list_that_cant_be_read_is_couldnt_check(write, text, why):
    result = checked(write(LIST, text))
    assert result.answer is Answer.COULDNT_CHECK
    assert why in result.reason


def test_a_missing_list_or_folder_or_an_unreadable_file_is_couldnt_check(write, tmp_path):
    (tmp_path / "images/made/Dockerfile").write_bytes(b"\xff\xfe")
    result = checked(tmp_path)
    assert result.answer is Answer.COULDNT_CHECK and "images/made/Dockerfile" in result.reason

    (tmp_path / "images/made/Dockerfile").unlink()
    result = checked(tmp_path)
    assert result.answer is Answer.COULDNT_CHECK and "images/" in result.reason

    (tmp_path / LIST).unlink()
    assert checked(tmp_path).answer is Answer.COULDNT_CHECK
