"""The tests check. Every test file is collected, every collected test runs, and each passes,
except a test on the list of recorded failures, which fails in its call.

pytest runs once, or once for each part of the tests (`parts`). How the runs are judged together is
in `pytest_answer`.
"""

import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sds.checks.parts import Part
from sds.checks.pytest_answer import judge
from sds.checks.recorded_failures import read_recorded_failures
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tests_report import Report, read_report
from sds.checks.tool import run_tool

# pytest's time limit for the whole suite, and in CI for one part of it. The suite runs `make check`
# again inside it, in copies of the tree (`tests/checks/test_make_check.py`). A part's stays well
# inside its job's `timeout-minutes`, which `tests/checks/test_check_workflow.py` checks.
SECONDS = 2400
PART_SECONDS = 900
PLUGIN = "sds.checks.pytest_report"
REPORT_OPTION = "--sds-report"
PART_OPTION = "--sds-part"
# The variable that holds the address of the PostgreSQL server the tests make their databases on.
TEST_DATABASE = "SDS_TEST_DATABASE"
# The variable that says how many parts `make check` runs the tests in, side by side. Unset is one,
# which needs the least memory.
SIDE_BY_SIDE = "SDS_TESTS_SIDE_BY_SIDE"


def check_tests(root: Path) -> Found:
    _need_a_database()
    listed = read_recorded_failures(root)
    total = _side_by_side()
    parts = [Part(number, total) for number in range(1, total + 1)]
    if total == 1:
        # With no thread between them, stopping `make check` stops pytest.
        runs = [_run_or_reason(root, *parts)]
    else:
        with ThreadPoolExecutor(total) as pool:
            runs = list(pool.map(lambda part: _run_or_reason(root, part), parts))
    reports = [run for run in runs if isinstance(run, Report)]
    stopped = [run for run in runs if isinstance(run, str)]
    return judge(root, reports, listed, stopped)


def run_part(root: Path, part: Part, seconds: int = PART_SECONDS) -> Report:
    """What happened to each test of one part."""
    _need_a_database()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "report.json"
        arguments = ("-p", PLUGIN, REPORT_OPTION, str(path), PART_OPTION, str(part))
        output = run_tool(root, "pytest", *arguments, seconds=seconds)
        if not path.exists():
            raise output.unexpected("pytest")
        return read_report(path.read_bytes()).ended(output.code)


def _run_or_reason(root: Path, part: Part) -> Report | str:
    """A part that can't answer doesn't hide another's failure, so its reason is kept."""
    try:
        return run_part(root, part, SECONDS)
    except CouldntCheckError as error:
        return str(error)


def _need_a_database() -> None:
    if not os.environ.get(TEST_DATABASE):
        raise CouldntCheckError(
            f"{TEST_DATABASE} isn't set; it's the address of a PostgreSQL test database, and "
            "README.md says how to make one"
        )


def _side_by_side() -> int:
    given = os.environ.get(SIDE_BY_SIDE) or "1"
    if given not in {str(number) for number in range(1, 17)}:
        raise CouldntCheckError(f"{SIDE_BY_SIDE} is a number from 1 to 16")
    return int(given)
