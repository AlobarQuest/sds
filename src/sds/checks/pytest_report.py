"""A pytest plugin that runs one part of the tests and writes what happened to each.

pytest's exit code is 0 when tests are skipped, expected to fail, or filtered out, and 1 for a
crash as well as for a failing test. This file says which.
"""

from pathlib import Path

import pytest

from sds.checks.parts import Part, read_seconds, share_of
from sds.checks.pytest_check import PART_OPTION, REPORT_OPTION
from sds.checks.tests_report import Report


class Reporter:
    def __init__(self, path: Path, part: Part) -> None:
        self.path = path
        self.report = Report(part, collected=[])

    def pytest_itemcollected(self, item: pytest.Item) -> None:
        self.report.collected.append(item.nodeid)

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        if report.outcome != "passed":
            self.report.collection_errors[report.nodeid] = report.longreprtext

    def pytest_collection_modifyitems(self, items: list[pytest.Item]) -> None:
        """The part is cut from every test collected, before any filter, so each part's cut is the
        same."""
        part = share_of(self.report.part, self.report.collected, read_seconds())
        items[:] = [item for item in items if item.nodeid in part]

    @pytest.hookimpl(trylast=True)
    def pytest_runtest_teardown(self, item: pytest.Item) -> None:
        """A strict pass or an unexpected exception under the mark is reported as a plain failure.

        The mark is read after the test ran, so a mark the test added counts too.
        """
        if any(item.iter_markers("xfail")):
            self._add(item.nodeid, "expected failure")

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        self._add(report.nodeid, _outcome(report))
        seconds = self.report.seconds
        seconds[report.nodeid] = seconds.get(report.nodeid, 0.0) + report.duration
        if report.outcome == "failed":
            self.report.details[report.nodeid] = "\n".join([report.longreprtext, report.capstdout])

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self) -> None:
        self.path.write_text(self.report.written())

    def _add(self, test: str, outcome: str) -> None:
        self.report.outcomes.setdefault(test, []).append(outcome)


def _outcome(report: pytest.TestReport) -> str:
    if hasattr(report, "wasxfail"):
        return "expected failure"
    if report.outcome == "failed" and report.when != "call":
        return f"error in {report.when}"
    if report.outcome == "passed" and report.when != "call":
        return f"{report.when} done"
    return report.outcome


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(REPORT_OPTION, required=True, help="where to write the report")
    parser.addoption(PART_OPTION, required=True, help="the part of the tests to run, such as 2/4")


def pytest_configure(config: pytest.Config) -> None:
    path = Path(str(config.getoption(REPORT_OPTION)))
    part = Part.named(str(config.getoption(PART_OPTION)))
    config.pluginmanager.register(Reporter(path, part))
