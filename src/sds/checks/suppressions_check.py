"""Check that nothing turns lint, format, or types off for a line, a file, or a folder.

It fails on a comment that Ruff or Pyright takes as an instruction, in any Python file, and on a
configuration file for either tool other than the root `pyproject.toml`, or one that the root names
to extend. The lint, format, and types checks name the root file when they run, so a second one
would change nothing there and mislead whoever reads it. Text in a string isn't a comment.

What the root `pyproject.toml` itself leaves out isn't examined: it's in one place, for review.
"""

import io
import re
import tokenize
import tomllib
from pathlib import Path

from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.static_checks import CONFIGURATION, SUFFIXES
from sds.checks.tree import files_in, text_of

SUPPRESSION = re.compile(
    r"\bnoqa\b|\btype:\s*ignore\b|\b(?:ruff|flake8|pyright|isort|fmt|yapf)\s*:", re.IGNORECASE
)
OTHER_CONFIGURATIONS = frozenset({"ruff.toml", ".ruff.toml", "pyrightconfig.json"})
# Each tool's key that names another configuration file to start from.
EXTENDS = {"ruff": "extend", "pyright": "extends"}


def check_suppressions(root: Path) -> Found:
    files = files_in(root)
    problems = [
        f"{path} is a second configuration file; {CONFIGURATION} is the one"
        for path in files
        if _is_a_second_configuration(path)
    ]
    problems += _extended(root)
    python = [path for path in files if path.suffix in SUFFIXES]
    for path in python:
        lines = _suppressions(path, text_of(root, path))
        problems += [f"{path}:{line} has a suppression comment" for line in lines]
    return Found(len(python), "files of Python", tuple(problems))


def _is_a_second_configuration(path: Path) -> bool:
    # In any case, because some file systems open a name in any case.
    name = path.name.lower()
    return name in OTHER_CONFIGURATIONS or (name == CONFIGURATION.name and path != CONFIGURATION)


def _extended(root: Path) -> list[str]:
    try:
        tools = tomllib.loads(text_of(root, CONFIGURATION)).get("tool", {})
        return [
            f"{CONFIGURATION} names another configuration file, at tool.{tool}.{key}"
            for tool, key in EXTENDS.items()
            if key in tools.get(tool, {})
        ]
    except (tomllib.TOMLDecodeError, AttributeError) as error:
        raise CouldntCheckError(f"{CONFIGURATION} can't be read: {error}") from error


def _suppressions(path: Path, source: str) -> list[int]:
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (SyntaxError, tokenize.TokenError) as error:
        raise CouldntCheckError(f"{path} can't be read as Python: {error}") from error
    comments = [token for token in tokens if token.type == tokenize.COMMENT]
    return [token.start[0] for token in comments if SUPPRESSION.search(token.string)]
