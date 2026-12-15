"""The build's commit, as an image holds it: 40 lowercase hex characters and a newline, or no
commit at all."""

import pytest

from sds.instance.build_commit import read_commit

BUILT_COMMIT = "d4" * 20


@pytest.mark.parametrize("text", [BUILT_COMMIT, f"{BUILT_COMMIT}\n"])
def test_a_commit_is_read(tmp_path, text):
    path = tmp_path / "commit"
    path.write_text(text)
    assert read_commit(path) == BUILT_COMMIT


@pytest.mark.parametrize(
    "text", ["", "d4" * 19, "D4" * 20, f" {BUILT_COMMIT}", f"{BUILT_COMMIT}\n\n"]
)
def test_text_that_isnt_a_commit_is_none(tmp_path, text):
    path = tmp_path / "commit"
    path.write_text(text)
    assert read_commit(path) is None


def test_no_file_is_none(tmp_path):
    assert read_commit(tmp_path / "missing") is None


def test_a_directory_is_none(tmp_path):
    assert read_commit(tmp_path) is None
