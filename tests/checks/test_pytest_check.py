"""The tests check, driven with the real pytest on small trees."""

import sys
from pathlib import Path

import pytest

from sds.checks.pytest_check import check_tests
from sds.checks.result import Answer
from sds.checks.run_check import run_check

GOOD = "def test_good():\n    pass\n"
IMPORT = "import pytest\n\n"


@pytest.fixture
def answer(tmp_path, monkeypatch):
    (tmp_path / ".venv").symlink_to(Path(sys.prefix))
    (tmp_path / "pyproject.toml").write_text('[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    (tmp_path / "tests").mkdir()

    def run(text, options="", name="test_one.py"):
        (tmp_path / "tests" / name).write_text(text)
        monkeypatch.setenv("PYTEST_ADDOPTS", options)
        return run_check("tests", lambda: check_tests(tmp_path))

    return run


def test_passing_tests_are_counted(answer):
    result = answer(GOOD)
    assert result.answer is Answer.PASSED
    assert result.examined == "1 tests collected: tests/test_one.py 1"


@pytest.mark.parametrize(
    "text",
    [
        "def test_bad():\n    assert False\n",
        IMPORT + "@pytest.mark.xfail\ndef test_bad():\n    assert False\n",
        IMPORT + "@pytest.mark.xfail\ndef test_bad():\n    pass\n",
        IMPORT + "@pytest.mark.xfail(strict=True)\ndef test_bad():\n    pass\n",
        IMPORT + "@pytest.mark.xfail(run=False)\ndef test_bad():\n    pass\n",
        IMPORT + "def test_bad():\n    pytest.xfail()\n",
    ],
)
def test_a_failing_or_expected_failure_test_is_failed_and_named(answer, text):
    result = answer(GOOD + text)
    assert result.answer is Answer.FAILED
    assert "test_bad" in result.reason


@pytest.mark.parametrize(
    "text",
    [
        IMPORT + "@pytest.mark.skip\ndef test_bad():\n    pass\n",
        IMPORT + "def test_bad():\n    pytest.skip()\n",
        IMPORT + "@pytest.mark.parametrize('a', [])\ndef test_bad(a):\n    pass\n",
        IMPORT + "@pytest.fixture\ndef a():\n    1 / 0\n\ndef test_bad(a):\n    pass\n",
        IMPORT + "@pytest.fixture\ndef a():\n    yield\n    1 / 0\n\ndef test_bad(a):\n    pass\n",
    ],
)
def test_a_test_that_did_not_run_is_couldnt_check_and_named(answer, text):
    result = answer(GOOD + text)
    assert result.answer is Answer.COULDNT_CHECK
    assert "test_bad" in result.reason


@pytest.mark.parametrize(
    "text",
    [
        "",
        "import no_such_module\n" + GOOD,
        "def test_good(:\n",
        IMPORT + "pytest.skip(allow_module_level=True)\n",
        "import os\n\n\ndef test_good():\n    os._exit(0)\n",
        "def test_good():\n    raise SystemExit(0)\n\ndef helper():\n    raise KeyboardInterrupt\n"
        + "\ndef test_stopped():\n    helper()\n",
    ],
)
def test_a_run_without_its_tests_is_not_passed(answer, text):
    assert answer(text).answer is not Answer.PASSED


@pytest.mark.parametrize(
    "options",
    [
        "-k nothing",
        "-k good",
        "--deselect tests/test_one.py::test_other",
        "--ignore tests/test_two.py",
        "--collect-only",
        "-m nothing",
        "--no-such-option",
        "-o python_files=test_one.py",
    ],
)
def test_a_filter_is_couldnt_check(answer, options):
    answer("def test_two():\n    pass\n", name="test_two.py")
    result = answer(GOOD + "\n\ndef test_other():\n    pass\n", options)
    assert result.answer is Answer.COULDNT_CHECK


def test_a_hook_that_drops_a_test_is_couldnt_check(answer):
    hook = "def pytest_collection_modifyitems(items):\n    items[:] = items[1:]\n"
    answer(hook, name="conftest.py")
    result = answer(GOOD + "\n\ndef test_other():\n    pass\n")
    assert result.answer is Answer.COULDNT_CHECK
    assert "test_good was collected and didn't run" in result.reason


def test_a_test_file_under_a_name_pytest_passes_over_is_couldnt_check(answer):
    answer(GOOD, name="misnamed.py")
    assert "tests/misnamed.py" in answer(GOOD).reason
