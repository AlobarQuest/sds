"""Check that every file of code sits in a named area, that each area has its statement, and that
no Python file in another area imports an area kept apart.

Two places outside the areas hold code that isn't SDS's own: an image's Dockerfile, in its own
directory under `images/`, and a deploy kit's files, in its own directory under `deploy/`, such as
the scripts that stand up the dev Coolify run. A deploy kit's tests sit in an area's tests.

Two directories under `tests/` hold tests and test setup that span the areas: the end-to-end tests,
which start every part, the landlord's too, and the fakes they share with an area's tests. They
sit outside every area, and may import any."""

import ast
from pathlib import Path

from sds.checks.areas import AREAS, Area
from sds.checks.image_pins_check import DOCKERFILE, IMAGES_DIRECTORY
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tree import files_in

SOURCE = Path("src/sds")
TESTS = Path("tests")
DEPLOY = Path("deploy")
STATEMENT_PARTS = ("Takes in:", "Gives out:")

# Anything these don't name is code, so a kind of file nobody thought of is reported.
NOT_CODE_SUFFIXES = frozenset({".md", ".toml", ".lock", ".yml"})
NOT_CODE_AT_ROOT = frozenset({"Makefile", ".gitignore", ".python-version"})
ACROSS_THE_AREAS = frozenset({"end_to_end", "fakes"})


def check_areas(root: Path) -> Found:
    code = [path for path in files_in(root) if _is_code(path)]
    problems = [f"{path} is outside every area" for path in code if not _in_an_area(root, path)]
    for area in AREAS:
        problems += _statement_problems(root, area)
    problems += _imports_of_apart_areas(root, code)
    return Found(len(code), "files of code", tuple(problems))


def _is_code(path: Path) -> bool:
    if path.parent == Path(".") and path.name in NOT_CODE_AT_ROOT:
        return False
    return path.suffix not in NOT_CODE_SUFFIXES


def _in_an_area(root: Path, path: Path) -> bool:
    """An image's Dockerfile sits in its own directory under `images/`, and a deploy kit's files
    in its own directory under `deploy/`."""
    if path.is_relative_to(IMAGES_DIRECTORY):
        return len(path.parts) == 3 and path.name == DOCKERFILE
    if path.is_relative_to(DEPLOY):
        return len(path.parts) == 3
    if path == SOURCE / "__init__.py":
        return _is_only_a_docstring(root / path)
    if _is_across_the_areas(path):
        return True
    return _area_of(path) in {area.directory for area in AREAS}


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


def _imports_of_apart_areas(root: Path, code: list[Path]) -> list[str]:
    problems = []
    for area in (area for area in AREAS if area.apart):
        module = f"sds.{area.directory}"
        for path in code:
            if _is_across_the_areas(path):
                continue
            if path.suffix == ".py" and _area_of(path) not in {None, area.directory}:
                if any(_is_within(name, module) for name in _imported(root, path)):
                    problems.append(f"{path} imports {area.name.lower()}, which no other area may")
    return problems


def _is_across_the_areas(path: Path) -> bool:
    return path.is_relative_to(TESTS) and _area_of(path) in ACROSS_THE_AREAS


def _area_of(path: Path) -> str | None:
    """The directory of the area `path` is in, when it's in a directory below an area's home."""
    for home in (SOURCE, TESTS):
        if path.is_relative_to(home) and len(path.relative_to(home).parts) > 1:
            return path.relative_to(home).parts[0]
    return None


def _is_within(name: str, module: str) -> bool:
    return name == module or name.startswith(f"{module}.")


def _imported(root: Path, path: Path) -> list[str]:
    """Every module `path` imports, by its full name, with each name a `from` import gives."""
    try:
        tree = ast.parse((root / path).read_text(), filename=str(path))
    except (SyntaxError, UnicodeDecodeError, OSError) as error:
        raise CouldntCheckError(f"{path} can't be read as Python: {type(error).__name__}") from None
    # Where a relative import starts from: `src/sds/release/part.py` is in `sds.release`.
    parent = ".".join(path.parts[1:-1] if path.is_relative_to(SOURCE) else path.parts[:-1])
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = _from_base(parent, node)
            names += [base] + [f"{base}.{alias.name}" for alias in node.names]
    return names


def _from_base(parent: str, node: ast.ImportFrom) -> str:
    if node.level == 0:
        return node.module or ""
    parts = parent.split(".")
    kept = parts[: len(parts) - node.level + 1]
    return ".".join([*kept, *([node.module] if node.module else [])])
