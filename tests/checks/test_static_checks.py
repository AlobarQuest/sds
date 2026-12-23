"""A tool that exits without its report says nothing about the code, and the real tools read the
root configuration and no other."""

import sys
from pathlib import Path

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.static_checks import check_format, check_lint, check_types


@pytest.fixture
def stub(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "part.py").touch()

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


@pytest.mark.parametrize("check", [check_lint, check_format])
def test_ruff_with_no_files_is_couldnt_check(stub, check):
    root = stub("ruff", 0, "[]")
    assert run_check("a", lambda: check(root)).answer is Answer.PASSED
    (root / "tests" / "part.py").unlink()
    assert run_check("a", lambda: check(root)).answer is Answer.COULDNT_CHECK


def test_types_with_no_files_is_couldnt_check(stub):
    root = stub("pyright", 0, '{"generalDiagnostics": [], "summary": {"filesAnalyzed": 0}}')
    assert run_check("a", lambda: check_types(root)).answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize("check", [check_lint, check_format])
def test_ruff_is_given_a_deploy_kits_python(stub, check):
    root = stub("ruff", 0, "[]")
    # A ruff that reports only when it isn't given the kit's file.
    (root / ".venv" / "bin" / "ruff").write_text(
        '#!/bin/sh\ncase "$*" in *deploy/dev/tool.py*) echo "[]"; exit 0;; esac\nexit 2\n'
    )
    (root / "deploy" / "dev").mkdir(parents=True)
    (root / "deploy" / "dev" / "tool.py").touch()
    assert run_check("a", lambda: check(root)).answer is Answer.PASSED


@pytest.mark.parametrize(
    ("check", "text", "second", "turned_off"),
    [
        (check_lint, "import os\n", "tests/ruff.toml", 'lint.select = ["E"]\n'),
        (check_lint, "import os\n", "ruff.toml", 'lint.select = ["E"]\n'),
        (check_format, "x = 'a'\n", "tests/ruff.toml", 'format.quote-style = "preserve"\n'),
        (check_types, 'x: int = "one"\n', "pyrightconfig.json", '{"ignore": ["tests"]}\n'),
    ],
)
def test_a_second_configuration_changes_no_answer(tmp_path, check, text, second, turned_off):
    (tmp_path / ".venv").symlink_to(Path(sys.prefix))
    (tmp_path / "pyproject.toml").write_text("[tool.ruff]\n\n[tool.pyright]\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "part.py").write_text(text)
    (tmp_path / second).write_text(turned_off)
    assert run_check("a", lambda: check(tmp_path)).answer is Answer.FAILED
