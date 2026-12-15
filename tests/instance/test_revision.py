"""The build's revision, as an image holds it: 40 lowercase hex characters and a newline, or no
revision at all."""

import pytest

from sds.instance.revision import read_revision

REVISION = "d4" * 20


@pytest.mark.parametrize("text", [REVISION, f"{REVISION}\n"])
def test_a_revision_is_read(tmp_path, text):
    path = tmp_path / "revision"
    path.write_text(text)
    assert read_revision(path) == REVISION


@pytest.mark.parametrize("text", ["", "d4" * 19, "D4" * 20, f" {REVISION}", f"{REVISION}\n\n"])
def test_text_that_isnt_a_revision_is_none(tmp_path, text):
    path = tmp_path / "revision"
    path.write_text(text)
    assert read_revision(path) is None


def test_no_file_is_none(tmp_path):
    assert read_revision(tmp_path / "missing") is None


def test_a_directory_is_none(tmp_path):
    assert read_revision(tmp_path) is None
