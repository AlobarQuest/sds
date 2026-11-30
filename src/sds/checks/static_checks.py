"""The lint, format, and types checks. A finding counts only if the tool reported it."""

import json
from pathlib import Path

from sds.checks.area_check import PACKAGE, TESTS
from sds.checks.run_check import Found
from sds.checks.tool import run_tool

SECONDS = 120
PYTHON_FILES = "Python files"
SUFFIXES = (".py", ".pyi")


def check_lint(root: Path) -> Found:
    return _ruff(root, "check")


def check_format(root: Path) -> Found:
    return _ruff(root, "format", "--check")


def _ruff(root: Path, *command: str) -> Found:
    shown = run_tool(root, "ruff", "check", "--show-files", ".", seconds=SECONDS)
    if shown.code != 0:
        raise shown.unexpected("ruff")
    seen = {_relative(root, line) for line in shown.stdout.splitlines()}
    python = {path for path in seen if path.suffix in SUFFIXES}
    passed_over = sorted(_python_files(root) - python)
    output = run_tool(root, "ruff", *command, "--output-format=json", ".", seconds=SECONDS)
    try:
        problems = tuple(_ruff_problem(root, finding) for finding in json.loads(output.stdout))
    except (ValueError, KeyError, TypeError) as error:
        raise output.unexpected("ruff") from error
    if output.code != (1 if problems else 0):
        raise output.unexpected("ruff")
    unchecked = tuple(f"ruff passed over {path}" for path in passed_over)
    return Found(len(python), PYTHON_FILES, problems, unchecked)


def _ruff_problem(root: Path, finding: dict) -> str:
    path = _relative(root, finding["filename"])
    return f"{path}:{finding['location']['row']} {finding['code']} {finding['message']}"


def check_types(root: Path) -> Found:
    # Without --pythonpath, Pyright resolves imports against the first Python on PATH.
    interpreter = str(root / ".venv" / "bin" / "python")
    arguments = ("--outputjson", "--pythonpath", interpreter)
    output = run_tool(root, "pyright", *arguments, seconds=SECONDS)
    try:
        report = json.loads(output.stdout)
        count = int(report["summary"]["filesAnalyzed"])
        errors = [d for d in report["generalDiagnostics"] if d["severity"] == "error"]
        problems = tuple(_type_problem(root, error) for error in errors)
    except (ValueError, KeyError, TypeError) as error:
        raise output.unexpected("pyright") from error
    if output.code != (1 if problems else 0):
        raise output.unexpected("pyright")
    # Pyright's report gives a count and no file names.
    on_disk = len(_python_files(root))
    unchecked = (f"pyright analyzed {count} of {on_disk} files",) if count < on_disk else ()
    return Found(count, PYTHON_FILES, problems, unchecked)


def _type_problem(root: Path, error: dict) -> str:
    line = error["range"]["start"]["line"] + 1
    return f"{_relative(root, error['file'])}:{line} {error['message']}"


def _python_files(root: Path) -> set[Path]:
    """The areas' files. A tool's own settings can pass over one of them without a word."""
    homes = (root / PACKAGE, root / TESTS)
    paths = [path for home in homes for path in home.rglob("*") if path.suffix in SUFFIXES]
    return {path.relative_to(root) for path in paths}


def _relative(root: Path, path: str) -> Path:
    return Path(path).relative_to(root) if Path(path).is_relative_to(root) else Path(path)
