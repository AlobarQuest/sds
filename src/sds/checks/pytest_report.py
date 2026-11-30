"""A pytest plugin that writes what happened to each test.

pytest's exit code is 0 when tests are skipped, expected to fail, or filtered out, and 1 for a
crash as well as for a failing test. This file says which.
"""

import json
from pathlib import Path

import pytest

from sds.checks.pytest_check import REPORT_OPTION


class Report:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.collected: list[str] = []
        self.collection_errors: dict[str, str] = {}
        self.outcomes: dict[str, list[str]] = {}
        self.details: dict[str, str] = {}

    def pytest_itemcollected(self, item: pytest.Item) -> None:
        self.collected.append(item.nodeid)

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        if report.outcome != "passed":
            self.collection_errors[report.nodeid] = report.longreprtext

    @pytest.hookimpl(trylast=True)
    def pytest_runtest_teardown(self, item: pytest.Item) -> None:
        """A strict pass or an unexpected exception under the mark is reported as a plain failure.

        The mark is read after the test ran, so a mark the test added counts too.
        """
        if any(item.iter_markers("xfail")):
            self.outcomes.setdefault(item.nodeid, []).append("expected failure")

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        self.outcomes.setdefault(report.nodeid, []).append(_outcome(report))
        if report.outcome == "failed":
            self.details[report.nodeid] = "\n".join([report.longreprtext, report.capstdout])

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self) -> None:
        contents = {
            "collected": self.collected,
            "collection_errors": self.collection_errors,
            "outcomes": self.outcomes,
            "details": self.details,
        }
        self.path.write_text(json.dumps(contents))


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


def pytest_configure(config: pytest.Config) -> None:
    path = Path(str(config.getoption(REPORT_OPTION)))
    config.pluginmanager.register(Report(path))
