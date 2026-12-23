"""The tests check. Every test file is collected, every collected test runs, and each passes,
except a test on the list of recorded failures, which fails in its call."""

import json
import os
import tempfile
from collections import Counter
from enum import Enum
from pathlib import Path

from sds.checks.recorded_failures import LIST, read_recorded_failures
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tool import Output, run_tool

# pytest's time limit. The suite runs `make check` again inside it, in copies of the tree
# (`tests/checks/test_make_check.py`), which is most of its time. It stays well inside the job's
# `timeout-minutes`, which `tests/checks/test_pytest_time_limit.py` checks.
SECONDS = 1500
PLUGIN = "sds.checks.pytest_report"
REPORT_OPTION = "--sds-report"
# The variable that holds the address of the PostgreSQL server the tests make their databases on.
TEST_DATABASE = "SDS_TEST_DATABASE"
NOT_TEST_FILES = ("conftest.py", "__init__.py")


def check_tests(root: Path) -> Found:
    if not os.environ.get(TEST_DATABASE):
        raise CouldntCheckError(
            f"{TEST_DATABASE} isn't set; it's the address of a PostgreSQL test database, and "
            "README.md says how to make one"
        )
    listed = read_recorded_failures(root)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "report.json"
        arguments = ("-p", PLUGIN, REPORT_OPTION, str(path))
        output = run_tool(root, "pytest", *arguments, seconds=SECONDS)
        if not path.exists():
            raise output.unexpected("pytest")
        report = json.loads(path.read_text())
    return _read(root, output, report, listed)


class Seen(Enum):
    PASSED = "passed"
    FAILED = "failed"
    UNCHECKED = "unchecked"
    RECORDED = "recorded"


def _read(root: Path, output: Output, report: dict, listed: dict[str, str]) -> Found:
    collected: list[str] = list(dict.fromkeys(report["collected"]))
    outcomes: dict[str, list[str]] = report["outcomes"]
    if not collected and not report["collection_errors"]:
        raise CouldntCheckError("0 tests collected")
    seen: dict[Seen, list[str]] = {kind: [] for kind in Seen}
    seen[Seen.UNCHECKED] += _not_run(root, report, collected, listed)
    for test in collected:
        kind, line = _judge(test, outcomes.get(test, []), listed, report["details"])
        seen[kind].append(line)
    problems, unchecked, recorded = seen[Seen.FAILED], seen[Seen.UNCHECKED], seen[Seen.RECORDED]
    if _exited_unexpectedly(output.code, bool(problems or unchecked), bool(recorded)):
        unchecked.append(f"pytest exited {output.code}")
    things = f"tests collected, {len(seen[Seen.PASSED])} passed: {_by_file(collected)}"
    notes = (f"recorded failures: {len(recorded)} failed", *(f"  {line}" for line in recorded))
    return Found(len(collected), things, tuple(problems), tuple(unchecked), notes)


def _not_run(root: Path, report: dict, collected: list[str], listed: dict[str, str]) -> list[str]:
    errors = report["collection_errors"].items()
    return [
        *(f"{name} couldn't be collected:\n{detail}" for name, detail in errors),
        *(f"no test in {path} was collected" for path in _left_out(root, collected)),
        *(f"{test} is on {LIST} and wasn't collected" for test in listed if test not in collected),
    ]


def _judge(
    test: str, outcomes: list[str], listed: dict[str, str], details: dict[str, str]
) -> tuple[Seen, str]:
    kind, reason = _listed(outcomes) if test in listed else _unlisted(outcomes)
    if kind is Seen.RECORDED:
        return kind, f"{test}: fixed by {listed[test]}"
    return kind, f"{test} {reason}\n{details.get(test, '')}".rstrip()


def _unlisted(outcomes: list[str]) -> tuple[Seen, str]:
    if problem := _problem(outcomes):
        return Seen.FAILED, problem
    if reason := _unchecked(outcomes):
        return Seen.UNCHECKED, reason
    return Seen.PASSED, ""


def _listed(outcomes: list[str]) -> tuple[Seen, str]:
    """A listed test is a recorded failure only when its setup ran, its call failed, and its
    teardown ran. Every other way it ran blocks."""
    if outcomes == ["setup done", "failed", "teardown done"]:
        return Seen.RECORDED, ""
    if "expected failure" in outcomes:
        return Seen.FAILED, "is marked as an expected failure"
    if reason := _unchecked(outcomes):
        return Seen.UNCHECKED, reason
    if outcomes == ["setup done", "passed", "teardown done"]:
        return Seen.FAILED, f"passed; take it off {LIST}"
    return Seen.UNCHECKED, f"ran as {outcomes}, which isn't a recorded failure"


def _exited_unexpectedly(code: int, blocked: bool, recorded: bool) -> bool:
    """pytest exits 1 for a failure, recorded or not, and 0 when every test passed."""
    if code == 1:
        return not (blocked or recorded)
    if code == 0:
        return recorded
    return True


def _problem(outcomes: list[str]) -> str:
    if "failed" in outcomes:
        return "failed"
    return "is marked as an expected failure" if "expected failure" in outcomes else ""


def _unchecked(outcomes: list[str]) -> str:
    if "skipped" in outcomes:
        return "was skipped"
    errors = [outcome for outcome in outcomes if outcome.startswith("error in")]
    if errors:
        return f"had an {errors[0]}"
    return "" if "passed" in outcomes else "was collected and didn't run"


def _left_out(root: Path, collected: list[str]) -> list[Path]:
    """Test files that pytest collected nothing from, because of a filter or a setting."""
    with_tests = {test.split("::")[0] for test in collected}
    in_tests = [p for p in (root / "tests").rglob("*.py") if p.name not in NOT_TEST_FILES]
    in_source = [*(root / "src").rglob("test_*.py"), *(root / "src").rglob("*_test.py")]
    paths = sorted(path.relative_to(root) for path in in_tests + in_source)
    return [path for path in paths if path.as_posix() not in with_tests]


def _by_file(collected: list[str]) -> str:
    counts = Counter(test.split("::")[0] for test in collected)
    return ", ".join(f"{path} {count}" for path, count in sorted(counts.items())) or "none"
