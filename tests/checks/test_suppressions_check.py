"""Each way of turning lint, format, or types off fails, and names its place."""

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.suppressions_check import check_suppressions

ROOT_SETTINGS = "[tool.ruff]\nline-length = 100\n\n[tool.pyright]\n"
PART = "src/sds/verify/part.py"


@pytest.fixture
def answer(tmp_path):
    def run(files, settings=ROOT_SETTINGS):
        for path, text in ({PART: "x = 1  # One.\n", "pyproject.toml": settings} | files).items():
            if text is not None:
                (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
                (tmp_path / path).write_text(text)
        return run_check("suppressions", lambda: check_suppressions(tmp_path))

    return run


def test_a_tree_with_only_the_root_configuration_is_passed(answer):
    result = answer({})
    assert result.answer is Answer.PASSED
    assert result.examined == "1 files of Python"


@pytest.mark.parametrize(
    "comment",
    [
        "# noqa",
        "#NOQA: F401",
        "# A reason. # noqa: F401",
        "# ruff: noqa",
        "# ruff: noqa: F401",
        "# ruff: disable[F401]",
        "# ruff: ignore[F401]",
        "# flake8: noqa",
        "# isort: skip_file",
        "# fmt: off",
        "# fmt:skip",
        "# yapf: disable",
        "# type: ignore",
        "# type:ignore[assignment]",
        "# pyright: ignore",
        "# pyright: basic",
        "# pyright: reportMissingImports=false",
    ],
)
@pytest.mark.parametrize("path", [PART, "tests/verify/test_part.py", "src/sds/verify/part.pyi"])
def test_a_suppression_comment_is_failed_and_named(answer, comment, path):
    result = answer({path: f"x = 1\ny = 2  {comment}\n"})
    assert result.answer is Answer.FAILED
    assert result.reason == f"{path}:2 has a suppression comment"


def test_text_in_a_string_isnt_a_comment(answer):
    assert answer({PART: 'x = "# noqa"\n"""\n# type: ignore\n"""\n'}).answer is Answer.PASSED


@pytest.mark.parametrize(
    "path",
    [
        "ruff.toml",
        ".ruff.toml",
        "pyrightconfig.json",
        "src/sds/verify/ruff.toml",
        "src/sds/verify/.ruff.toml",
        "src/sds/verify/pyproject.toml",
        "tests/pyrightconfig.json",
        "tests/Ruff.toml",
    ],
)
def test_a_second_configuration_file_is_failed_and_named(answer, path):
    result = answer({path: ""})
    assert result.answer is Answer.FAILED
    assert f"{path} is a second configuration file" in result.reason


@pytest.mark.parametrize(
    ("settings", "place"),
    [
        ('[tool.ruff]\nextend = "other.toml"\n', "tool.ruff.extend"),
        ('[tool.pyright]\nextends = "other.json"\n', "tool.pyright.extends"),
    ],
)
def test_a_configuration_that_the_root_names_is_failed(answer, settings, place):
    result = answer({}, settings)
    assert result.answer is Answer.FAILED
    assert place in result.reason


@pytest.mark.parametrize(
    ("files", "settings"),
    [
        ({PART: "x = (\n"}, ROOT_SETTINGS),
        ({}, None),
        ({}, "[tool\n"),
        ({}, "tool = 1\n"),
        ({PART: None}, ROOT_SETTINGS),
    ],
    ids=["not Python", "no root settings", "not TOML", "not tables", "no Python file"],
)
def test_what_cant_be_examined_is_couldnt_check(answer, files, settings):
    assert answer(files, settings).answer is Answer.COULDNT_CHECK
