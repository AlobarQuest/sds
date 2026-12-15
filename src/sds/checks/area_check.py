"""Check that every file of code sits in a named area, and that each area has its statement."""

import ast
from pathlib import Path

from sds.checks.areas import AREAS, Area
from sds.checks.image_pins_check import DOCKERFILE, IMAGES_DIRECTORY
from sds.checks.run_check import Found
from sds.checks.tree import files_in

SOURCE = Path("src/sds")
TESTS = Path("tests")
STATEMENT_PARTS = ("Takes in:", "Gives out:")

# Anything these don't name is code, so a kind of file nobody thought of is reported.
NOT_CODE_SUFFIXES = frozenset({".md", ".toml", ".lock", ".yml"})
NOT_CODE_AT_ROOT = frozenset({"Makefile", ".gitignore", ".python-version"})


def check_areas(root: Path) -> Found:
    code = [path for path in files_in(root) if _is_code(path)]
    problems = [f"{path} is outside every area" for path in code if not _in_an_area(root, path)]
    for area in AREAS:
        problems += _statement_problems(root, area)
    return Found(len(code), "files of code", tuple(problems))


def _is_code(path: Path) -> bool:
    if path.parent == Path(".") and path.name in NOT_CODE_AT_ROOT:
        return False
    return path.suffix not in NOT_CODE_SUFFIXES


def _in_an_area(root: Path, path: Path) -> bool:
    """An image's Dockerfile sits in its own directory under `images/`."""
    if path.is_relative_to(IMAGES_DIRECTORY):
        return len(path.parts) == 3 and path.name == DOCKERFILE
    if path == SOURCE / "__init__.py":
        return _is_only_a_docstring(root / path)
    directories = {area.directory for area in AREAS}
    for home in (SOURCE, TESTS):
        if path.is_relative_to(home):
            below = path.relative_to(home).parts
            return len(below) > 1 and below[0] in directories
    return False


def _is_only_a_docstring(path: Path) -> bool:
    module = ast.parse(path.read_text())
    return len(module.body) == 1 and ast.get_docstring(module) is not None


def _statement_problems(root: Path, area: Area) -> list[str]:
    path = SOURCE / area.directory / "__init__.py"
    if not (root / path).is_file():
        return [f"{path} is missing, so {area.name} has no statement"]
    statement = ast.get_docstring(ast.parse((root / path).read_text())) or ""
    paragraphs = statement.split("\n\n")
    problems = []
    if paragraphs[0] != f"{area.name}.":
        problems.append(f"{path} doesn't start with the area's name, {area.name}")
    for part in STATEMENT_PARTS:
        if not any(p.startswith(part) and p.removeprefix(part).strip() for p in paragraphs):
            problems.append(f"{path} doesn't state what follows '{part}'")
    return problems
