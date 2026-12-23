"""Check that every place naming uv's version names the same one.

uv isn't in `uv.lock`, so its version is named in four kinds of place: the `uv` image in
`images/base/Dockerfile`, the build backend `uv_build==<version>` in `pyproject.toml`, which uv of
that version holds inside, and each `astral-sh/setup-uv` step's `version` in the workflows. A step
with no `version` takes whatever uv is newest, so it's a finding. Dependabot moves one place at a
time; this check fails until a person moves the others with it
(`docs/operations/dependency-updates.md`).
"""

import re
from pathlib import Path
from typing import Final

from sds.checks.base_images import BaseImagesError, read_base_images
from sds.checks.run_check import CouldntCheckError, Found

THINGS: Final = "places that name uv's version"
UV_STAGE: Final = "uv"
PYPROJECT: Final = Path("pyproject.toml")
WORKFLOWS: Final = Path(".github/workflows")
BUILD_BACKEND: Final = re.compile(r'"uv_build==(?P<version>[^"]+)"')
SETUP_UV: Final = re.compile(r"^(?P<indent> *)- uses: astral-sh/setup-uv@", re.M)
STEP_VERSION: Final = re.compile(r'^ +version: "(?P<version>[^"]+)"$')


def check_uv_version(root: Path) -> Found:
    places = [_image(root), _build_backend(root)]
    missing: list[str] = []
    for workflow in sorted((root / WORKFLOWS).glob("*.yml")):
        found, unnamed = _setup_steps(root, workflow)
        places.extend(found)
        missing.extend(unnamed)
    problems = list(missing)
    if len({version for _, version in places}) > 1:
        named = ", ".join(f"{place} names {version}" for place, version in places)
        problems.append(f"uv's version isn't one: {named}")
    return Found(len(places) + len(missing), THINGS, tuple(problems))


def _image(root: Path) -> tuple[str, str]:
    try:
        images = read_base_images(root)
    except BaseImagesError as error:
        raise CouldntCheckError(str(error)) from error
    if UV_STAGE not in images:
        raise CouldntCheckError("images/base/Dockerfile has no uv image")
    return "images/base/Dockerfile", images[UV_STAGE].tag


def _build_backend(root: Path) -> tuple[str, str]:
    found = BUILD_BACKEND.findall(_read(root / PYPROJECT, root))
    if len(found) != 1:
        raise CouldntCheckError(f"{PYPROJECT} doesn't name uv_build's version exactly once")
    return str(PYPROJECT), found[0]


def _setup_steps(root: Path, workflow: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Each setup-uv step's version, and each step that names none."""
    name = workflow.relative_to(root).as_posix()
    lines = _read(workflow, root).splitlines()
    found: list[tuple[str, str]] = []
    missing: list[str] = []
    for number, line in enumerate(lines):
        step = SETUP_UV.match(line)
        if step is None:
            continue
        version = _step_version(lines[number + 1 :], len(step["indent"]))
        place = f"{name} line {number + 1}"
        if version is None:
            missing.append(f"{place}'s setup-uv step names no version")
        else:
            found.append((place, version))
    return found, missing


def _step_version(rest: list[str], indent: int) -> str | None:
    """The `version` in the step's own lines, which end at the next line indented no deeper."""
    for line in rest:
        if line.strip() and len(line) - len(line.lstrip(" ")) <= indent:
            return None
        found = STEP_VERSION.match(line)
        if found is not None:
            return found["version"]
    return None


def _read(path: Path, root: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        name = path.relative_to(root).as_posix()
        raise CouldntCheckError(f"{name} can't be read: {type(error).__name__}") from error
