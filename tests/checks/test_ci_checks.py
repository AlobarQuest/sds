"""CI's last job: what it answers from what the other jobs left, and from how they ended."""

import json
import sys
from pathlib import Path

import pytest

from sds.checks import ci_checks
from sds.checks.ci_checks import JOBS_BEFORE, OTHERS_FILE, check_combined, check_others, check_part
from sds.checks.own_checks import CHECKS, TESTS
from sds.checks.parts import Part
from sds.checks.pytest_check import TEST_DATABASE
from sds.checks.recorded_failures import LIST
from sds.checks.result import Answer, combine
from sds.checks.run_check import Found

FILE = "tests/verify/test_one.py"
FOUR = "".join(f"def test_{n}():\n    pass\n\n\n" for n in range(4))
ENDED = {"tests": {"result": "success", "outputs": {}}, "others": {"result": "success"}}


def passes(root):
    return Found(1, "files")


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """A small tree whose other checks pass, and the real pytest runs its four tests."""
    root = tmp_path / "tree"
    (root / FILE).parent.mkdir(parents=True)
    (root / FILE).write_text(FOUR)
    (root / ".venv").symlink_to(Path(sys.prefix))
    (root / "pyproject.toml").write_text('[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    (root / LIST).parent.mkdir(parents=True)
    (root / LIST).write_text("")
    monkeypatch.chdir(root)
    monkeypatch.setenv(TEST_DATABASE, "postgresql://localhost/sds_test")
    monkeypatch.setattr("sds.checks.own_checks.check_import", lambda root: None)
    checks = tuple((name, check if name == TESTS else passes) for name, check in CHECKS)
    monkeypatch.setattr(ci_checks, "CHECKS", checks)
    return root


@pytest.fixture
def results(tree, tmp_path):
    """What the jobs of a run that passed leave: two parts' reports and the other checks'."""
    directory = tmp_path / "results"
    left = [*check_part(directory, Part(1, 2)), *check_part(directory, Part(2, 2))]
    left += check_others(directory)
    assert {result.answer for result in left} == {Answer.PASSED}
    return directory


def combined(directory, ended=ENDED):
    results = list(check_combined(directory, json.dumps(ended)))
    assert [result.check for result in results] == [*(name for name, _ in CHECKS), "jobs"]
    return combine("all checks", results).answer, {r.check: r.reason for r in results}


def change(path, **changed):
    path.write_text(json.dumps(json.loads(path.read_text()) | changed))


def report(directory, number):
    return directory / f"tests-part-{number}.json"


def job_ended(result):
    return ENDED | {"tests": {"result": result}}


def test_every_test_run_once_and_every_job_ended_is_passed(results):
    answer, reasons = combined(results)
    assert answer is Answer.PASSED, reasons


def test_a_test_that_no_part_ran_is_couldnt_check(results):
    outcomes = json.loads(report(results, 2).read_text())["outcomes"]
    left_out, _ = outcomes.popitem()
    change(report(results, 2), outcomes=outcomes)
    answer, reasons = combined(results)
    assert answer is Answer.COULDNT_CHECK
    assert f"{left_out} was collected and didn't run" in reasons[TESTS]


def test_a_test_that_two_parts_ran_is_failed(results):
    first, second = (json.loads(report(results, n).read_text())["outcomes"] for n in (1, 2))
    doubled = next(iter(first))
    change(report(results, 2), outcomes=second | {doubled: first[doubled]})
    answer, reasons = combined(results)
    assert answer is Answer.FAILED
    assert f"{doubled} ran in 2 parts" in reasons[TESTS]


def test_a_part_that_failed_is_failed(tree, results):
    (tree / FILE).write_text(FOUR.replace("test_3():\n    pass", "test_3():\n    assert False"))
    [part] = check_part(results, Part(2, 2))
    assert part.answer is Answer.FAILED
    answer, reasons = combined(results, job_ended("failure"))
    assert answer is Answer.FAILED
    assert f"{FILE}::test_3 failed" in reasons[TESTS]


@pytest.mark.parametrize("ended", ["cancelled", "skipped", "failure", None])
def test_a_job_that_didnt_end_in_success_is_never_passed(results, ended):
    """Even with every result there, as when an earlier try of the run left them."""
    answer, reasons = combined(results, job_ended(ended))
    assert answer is Answer.COULDNT_CHECK
    assert f"the tests job ended as {ended}" in reasons["jobs"]


@pytest.mark.parametrize("ended", ["cancelled", "success"])
def test_a_part_with_no_result_is_couldnt_check(results, ended):
    report(results, 2).unlink()
    answer, reasons = combined(results, job_ended(ended))
    assert answer is Answer.COULDNT_CHECK
    assert "part 2/2 left no reports" in reasons[TESTS]


def test_a_failure_outranks_another_part_that_was_cancelled(tree, results):
    (tree / FILE).write_text(FOUR.replace("pass", "assert False"))
    list(check_part(results, Part(1, 2)))
    report(results, 2).unlink()
    assert combined(results, job_ended("cancelled"))[0] is Answer.FAILED


def test_no_results_at_all_is_couldnt_check(tree, tmp_path):
    answer, reasons = combined(tmp_path / "nowhere", job_ended("skipped"))
    assert answer is Answer.COULDNT_CHECK
    assert all(reasons.values())


@pytest.mark.parametrize("text", ["", "{", "[]", '{"part": "2/2"}', '{"part": 2}'])
def test_a_report_that_cant_be_read_is_couldnt_check_and_named(results, text):
    report(results, 2).write_text(text)
    answer, reasons = combined(results)
    assert answer is Answer.COULDNT_CHECK
    assert "tests-part-2.json" in reasons[TESTS]


def test_parts_of_different_trees_are_couldnt_check(results):
    collected = json.loads(report(results, 2).read_text())["collected"]
    change(report(results, 2), collected=[*collected, f"{FILE}::test_other"])
    answer, reasons = combined(results)
    assert answer is Answer.COULDNT_CHECK
    assert "collected different tests" in reasons[TESTS]


def test_another_check_that_failed_is_failed(results):
    path = results / OTHERS_FILE
    lint = {"answer": "failed", "reason": "a finding", "examined": "", "notes": []}
    change(path, lint=lint)
    answer, reasons = combined(results)
    assert answer is Answer.FAILED
    assert reasons["lint"] == "a finding"


@pytest.mark.parametrize("text", [None, "", "[]", '{"lint": 1}', '{"lint": {"answer": "fine"}}'])
def test_other_checks_with_no_result_are_couldnt_check(results, text):
    if text is None:
        (results / OTHERS_FILE).unlink()
    else:
        (results / OTHERS_FILE).write_text(text)
    answer, reasons = combined(results)
    assert answer is Answer.COULDNT_CHECK
    assert all(reasons[name] for name, _ in CHECKS if name != TESTS)


def test_another_check_missing_from_the_results_is_couldnt_check(results):
    path = results / OTHERS_FILE
    given = json.loads(path.read_text())
    del given["words"]
    path.write_text(json.dumps(given))
    answer, reasons = combined(results)
    assert answer is Answer.COULDNT_CHECK
    assert [name for name, reason in reasons.items() if reason] == ["words"]


@pytest.mark.parametrize("name", JOBS_BEFORE)
def test_a_job_that_isnt_named_is_couldnt_check(results, name):
    answer, reasons = combined(results, {job: ENDED[job] for job in ENDED if job != name})
    assert answer is Answer.COULDNT_CHECK
    assert f"the {name} job ended as None" in reasons["jobs"]


@pytest.mark.parametrize("jobs", ["", "{}", "[]", '{"tests": "success"}'])
def test_not_knowing_how_the_jobs_ended_is_couldnt_check(results, jobs):
    *_, last = check_combined(results, jobs)
    assert last.answer is Answer.COULDNT_CHECK
