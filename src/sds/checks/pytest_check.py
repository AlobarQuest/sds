"""The tests check. Every test file is collected, every collected test runs, and each passes."""

import json
import tempfile
from collections import Counter
from pathlib import Path

from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tool import Output, run_tool

SECONDS = 1200
PLUGIN = "sds.checks.pytest_report"
REPORT_OPTION = "--sds-report"
NOT_TEST_FILES = ("conftest.py", "__init__.py")


def check_tests(root: Path) -> Found:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "report.json"
        arguments = ("-p", PLUGIN, REPORT_OPTION, str(path))
        output = run_tool(root, "pytest", *arguments, seconds=SECONDS)
        if not path.exists():
            raise output.unexpected("pytest")
        report = json.loads(path.read_text())
    return _read(root, output, report)


def _read(root: Path, output: Output, report: dict) -> Found:
    collected: list[str] = list(dict.fromkeys(report["collected"]))
    outcomes: dict[str, list[str]] = report["outcomes"]
    if not collected and not report["collection_errors"]:
        raise CouldntCheckError("0 tests collected")
    problems = []
    unchecked = [
        f"{name} couldn't be collected:\n{detail}"
        for name, detail in report["collection_errors"].items()
    ]
    unchecked += [f"no test in {path} was collected" for path in _left_out(root, collected)]
    for test in collected:
        detail = report["details"].get(test, "")
        if problem := _problem(outcomes.get(test, [])):
            problems.append(f"{test} {problem}\n{detail}".rstrip())
        elif reason := _unchecked(outcomes.get(test, [])):
            unchecked.append(f"{test} {reason}\n{detail}".rstrip())
    if output.code not in (0, 1) or (output.code == 1 and not problems and not unchecked):
        unchecked.append(f"pytest exited {output.code}")
    return Found(
        len(collected), f"tests collected: {_by_file(collected)}", tuple(problems), tuple(unchecked)
    )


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
    in_package = [*(root / "src").rglob("test_*.py"), *(root / "src").rglob("*_test.py")]
    paths = sorted(path.relative_to(root) for path in in_tests + in_package)
    return [path for path in paths if path.as_posix() not in with_tests]


def _by_file(collected: list[str]) -> str:
    counts = Counter(test.split("::")[0] for test in collected)
    return ", ".join(f"{path} {count}" for path, count in sorted(counts.items())) or "none"
