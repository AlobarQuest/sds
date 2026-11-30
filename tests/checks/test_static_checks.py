"""A tool that exits without its report says nothing about the code."""

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.static_checks import check_format, check_lint, check_types


@pytest.fixture
def stub(tmp_path):
    def make(tool, code, stdout=""):
        path = tmp_path / ".venv" / "bin" / tool
        path.parent.mkdir(parents=True)
        path.write_text(f"#!/bin/sh\ncat <<'END'\n{stdout}\nEND\nexit {code}\n")
        path.chmod(0o755)
        return tmp_path

    return make


CHECKS = [(check_lint, "ruff"), (check_format, "ruff"), (check_types, "pyright")]


@pytest.mark.parametrize(("check", "tool"), CHECKS)
@pytest.mark.parametrize("code", [0, 1, 2])
def test_a_tool_with_no_report_is_couldnt_check(stub, check, tool, code):
    root = stub(tool, code)
    assert run_check("a", lambda: check(root)).answer is Answer.COULDNT_CHECK


def test_format_with_no_files_is_couldnt_check(stub):
    root = stub("ruff", 0, "warning: No Python files found under the given path(s)")
    assert run_check("a", lambda: check_format(root)).answer is Answer.COULDNT_CHECK


def test_types_with_no_files_is_couldnt_check(stub):
    root = stub("pyright", 0, '{"generalDiagnostics": [], "summary": {"filesAnalyzed": 0}}')
    assert run_check("a", lambda: check_types(root)).answer is Answer.COULDNT_CHECK
