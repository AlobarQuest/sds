"""The tests check, driven with the real pytest on small trees."""

import sys
from pathlib import Path

import pytest

from sds.checks.pytest_check import SIDE_BY_SIDE, TEST_DATABASE, check_tests
from sds.checks.recorded_failures import LIST
from sds.checks.result import Answer
from sds.checks.run_check import run_check

GOOD = "def test_good():\n    pass\n"
IMPORT = "import pytest\n\n"


@pytest.fixture
def answer(tmp_path, monkeypatch):
    (tmp_path / ".venv").symlink_to(Path(sys.prefix))
    (tmp_path / "pyproject.toml").write_text('[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    (tmp_path / "tests").mkdir()
    (tmp_path / LIST).parent.mkdir(parents=True)
    (tmp_path / LIST).write_text("")
    # These trees use no database. The check asks only that one is named.
    monkeypatch.setenv(TEST_DATABASE, "postgresql://localhost/sds_test")
    monkeypatch.delenv(SIDE_BY_SIDE, raising=False)

    def run(text, options="", name="test_one.py", listed=""):
        (tmp_path / "tests" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "tests" / name).write_text(text)
        (tmp_path / LIST).write_text(listed)
        monkeypatch.setenv("PYTEST_ADDOPTS", options)
        return run_check("tests", lambda: check_tests(tmp_path))

    return run


def test_passing_tests_are_counted(answer):
    result = answer(GOOD)
    assert result.answer is Answer.PASSED
    assert result.examined == "1 tests collected, 1 passed: tests/test_one.py 1"
    assert result.notes == ("recorded failures: 0 failed",)


@pytest.mark.parametrize("value", [None, ""])
def test_no_test_database_is_couldnt_check_and_named(answer, monkeypatch, value):
    if value is None:
        monkeypatch.delenv(TEST_DATABASE)
    else:
        monkeypatch.setenv(TEST_DATABASE, value)
    result = answer("def test_bad():\n    assert False\n")
    assert result.answer is Answer.COULDNT_CHECK
    assert "SDS_TEST_DATABASE isn't set" in result.reason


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


RULE_FILE = "verify/test_rule_5.py"
RULE_TEST = "tests/verify/test_rule_5.py::test_rule_5_bad"
LISTED = f'[[failure]]\ntest = "{RULE_TEST}"\nfinding = "ORCH-070"\n'
FAILS = "def test_rule_5_bad():\n    assert False\n"
PASSES = "def test_rule_5_bad():\n    pass\n"
BROKEN_FIXTURE = IMPORT + "@pytest.fixture\ndef a():\n    yield\n    1 / 0\n\n"


def test_a_listed_test_that_fails_is_a_recorded_failure(answer):
    result = answer(GOOD + FAILS, name=RULE_FILE, listed=LISTED)
    assert result.answer is Answer.PASSED
    assert result.examined.startswith("2 tests collected, 1 passed:")
    assert result.notes == (
        "recorded failures: 1 failed",
        f"  {RULE_TEST}: fixed by finding ORCH-070",
    )


def test_an_unlisted_failing_rule_test_is_failed(answer):
    result = answer(GOOD + FAILS, name=RULE_FILE)
    assert result.answer is Answer.FAILED
    assert result.notes == (
        "recorded failures: 0 failed",
        "why the tests didn't pass: 1",
        f"  {RULE_TEST} failed",
    )


def test_each_reason_the_tests_didnt_pass_is_named_on_a_line_of_its_own(answer):
    skipped = "@pytest.mark.skip\ndef test_left():\n    pass\n\n\n"
    bad = "def test_bad():\n    assert 1 == 2\n\n\ndef test_worse():\n    assert 3 == 4\n"
    result = answer(IMPORT + skipped + bad)
    assert result.answer is Answer.FAILED
    assert result.notes[1:] == (
        "why the tests didn't pass: 3",
        "  tests/test_one.py::test_bad failed",
        "  tests/test_one.py::test_worse failed",
        "  tests/test_one.py::test_left was skipped",
    )


@pytest.mark.parametrize(
    ("text", "answer_is", "reason"),
    [
        (PASSES, Answer.FAILED, "passed; take it off " + str(LIST)),
        (IMPORT + "@pytest.mark.xfail\n" + FAILS, Answer.FAILED, "marked as an expected failure"),
        (IMPORT + "@pytest.mark.xfail(strict=True)\n" + PASSES, Answer.FAILED, "marked as an"),
        (IMPORT + "@pytest.mark.xfail(raises=KeyError)\n" + FAILS, Answer.FAILED, "marked as an"),
        (
            IMPORT + "def test_rule_5_bad(request):\n"
            "    request.applymarker(pytest.mark.xfail(strict=True))\n",
            Answer.FAILED,
            "marked as an",
        ),
        (IMPORT + "@pytest.mark.skip\n" + FAILS, Answer.COULDNT_CHECK, "was skipped"),
        (
            IMPORT + "@pytest.fixture\ndef a():\n    1 / 0\n\n"
            "def test_rule_5_bad(a):\n    assert False\n",
            Answer.COULDNT_CHECK,
            "had an error in setup",
        ),
        (
            BROKEN_FIXTURE + "def test_rule_5_bad(a):\n    pass\n",
            Answer.COULDNT_CHECK,
            "had an error in teardown",
        ),
        (
            BROKEN_FIXTURE + "def test_rule_5_bad(a):\n    assert False\n",
            Answer.COULDNT_CHECK,
            "had an error in teardown",
        ),
        ("def test_rule_5_other():\n    assert False\n", Answer.FAILED, "wasn't collected"),
        ("import no_such_module\n" + FAILS, Answer.COULDNT_CHECK, "wasn't collected"),
    ],
    ids=[
        "passes",
        "expected failure",
        "strict pass",
        "other exception",
        "mark added in the test",
        "skipped",
        "setup error",
        "teardown error",
        "failure and teardown error",
        "not there",
        "collection error",
    ],
)
def test_a_listed_test_that_isnt_a_clean_failure_blocks(answer, text, answer_is, reason):
    result = answer(GOOD + text, name=RULE_FILE, listed=LISTED)
    assert result.answer is answer_is
    assert f"{RULE_TEST} " in result.reason
    assert reason in result.reason
    assert result.notes[0] == "recorded failures: 0 failed"
    assert result.notes[1].startswith("why the tests didn't pass: ")
    assert any(RULE_TEST in note and reason in note for note in result.notes[2:])


@pytest.mark.parametrize("options", ["--runxfail", "-o xfail_strict=true", "-p no:skipping"])
def test_an_option_cannot_make_a_marked_test_a_recorded_failure(answer, options):
    marked = IMPORT + "@pytest.mark.xfail\n" + FAILS
    result = answer(GOOD + marked, options, name=RULE_FILE, listed=LISTED)
    assert result.answer is Answer.FAILED
    assert "marked as an expected failure" in result.reason


def test_a_list_it_cant_read_is_couldnt_check(answer):
    result = answer(GOOD + FAILS, name=RULE_FILE, listed="[[failure]\n")
    assert result.answer is Answer.COULDNT_CHECK
    assert str(LIST) in result.reason


SIX = "".join(f"def test_{n}():\n    pass\n\n\n" for n in range(6))


def test_parts_run_side_by_side_are_judged_as_one_suite(answer, monkeypatch):
    monkeypatch.setenv(SIDE_BY_SIDE, "3")
    result = answer(SIX)
    assert result.answer is Answer.PASSED
    assert result.examined.startswith("6 tests collected, 6 passed")
    assert [note.split(": ")[0] for note in result.notes[1:]] == [
        f"part {number}/3 of the tests" for number in (1, 2, 3)
    ]


def test_a_part_that_stops_doesnt_hide_another_parts_failure(answer, monkeypatch):
    monkeypatch.setenv(SIDE_BY_SIDE, "2")
    stops = "import os\n\n\ndef test_a():\n    os._exit(0)\n"
    result = answer(stops + "\n\ndef test_b():\n    assert False\n")
    assert result.answer is Answer.FAILED
    assert "test_b failed" in result.reason
    assert "part 1/2 left no reports" in result.reason


@pytest.mark.parametrize("value", ["0", "17", "two"])
def test_a_number_of_parts_it_cant_use_is_couldnt_check(answer, monkeypatch, value):
    monkeypatch.setenv(SIDE_BY_SIDE, value)
    result = answer(GOOD)
    assert result.answer is Answer.COULDNT_CHECK
    assert SIDE_BY_SIDE in result.reason
