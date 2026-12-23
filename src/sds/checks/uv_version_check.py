"""Check that every place naming uv's version names the same one.

uv isn't in `uv.lock`, so its version is named in four kinds of place: the `uv` image in
`images/base/Dockerfile`, the build backend `uv_build==<version>` in `pyproject.toml`, which uv of
that version holds inside, and each `astral-sh/setup-uv` step's `version` in the workflows. A step
with no `version` takes whatever uv is newest, so it's a finding. The workflows are read as text: a
step's `uses:` may be on its dash's line or on a later one, and a line that names the action in any
other form, such as a flow mapping, is couldn't check, so none is passed over. Dependabot moves one
place at a time; this check fails until a person moves the others with it
(`docs/operations/dependency-updates.md`).
"""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from sds.checks.base_images import BaseImagesError, read_base_images
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.workflows import workflow_files

THINGS: Final = "places that name uv's version"
UV_STAGE: Final = "uv"
PYPROJECT: Final = Path("pyproject.toml")
BUILD_BACKEND: Final = re.compile(r'"uv_build==(?P<version>[^"]+)"')
# Any line that names the action, in any form: one `SETUP_UV` doesn't read is couldn't check.
MENTIONS_SETUP_UV: Final = re.compile(r"astral-sh/setup-uv@", re.I)
SETUP_UV: Final = re.compile(
    r"(?P<before> *(?:- +)?)uses: +(?P<quote>['\"]?)astral-sh/setup-uv@[^'\"\s#]+(?P=quote)"
    r"\s*(?:\s#.*)?",
    re.I,
)
STEP_START: Final = re.compile(r" *-(?: |$)")
WITH: Final = re.compile(r" *(?:- +)?with:")
STEP_VERSION: Final = re.compile(r'^ +version: "(?P<version>[^"]+)"$')


def check_uv_version(root: Path) -> Found:
    places = [_image(root), _build_backend(root)]
    missing: list[str] = []
    unplaced: list[str] = []
    for workflow in workflow_files(root):
        for place, step in _setup_steps(root, workflow):
            if step is None:
                unplaced.append(f"{place} names setup-uv in a form the check can't read")
            elif (version := _step_version(step)) is None:
                missing.append(f"{place}'s setup-uv step names no version")
            else:
                places.append((place, version))
    problems = list(missing)
    if len({version for _, version in places}) > 1:
        named = ", ".join(f"{place} names {version}" for place, version in places)
        problems.append(f"uv's version isn't one: {named}")
    return Found(len(places) + len(missing), THINGS, tuple(problems), tuple(unplaced))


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


def _setup_steps(root: Path, workflow: Path) -> Iterator[tuple[str, list[str] | None]]:
    """The place of each line that names setup-uv, and its step's lines, or None when it can't be
    placed in a step."""
    name = workflow.relative_to(root).as_posix()
    # A comment may be indented less than the step it's in, so it's no part of the shape.
    numbered = [
        (number, line)
        for number, line in enumerate(_read(workflow, root).splitlines(), start=1)
        if line.strip() and not line.lstrip().startswith("#")
    ]
    lines = [line for _, line in numbered]
    for index, (number, line) in enumerate(numbered):
        if MENTIONS_SETUP_UV.search(line) is not None:
            yield f"{name} line {number}", _step(lines, index)


def _step(lines: list[str], index: int) -> list[str] | None:
    """The lines of the step whose `uses:` is at `index`, or None when that isn't a step's key."""
    used = SETUP_UV.fullmatch(lines[index])
    if used is None:
        return None
    start = index
    if "-" not in used["before"]:
        # The step's other keys are as deep as `uses:`, so the first line less deep is its dash's.
        start = _above(lines, index)
    if STEP_START.match(lines[start]) is None:
        return None
    dash = _indent(lines[start])
    end = next(
        (at for at in range(start + 1, len(lines)) if _indent(lines[at]) <= dash), len(lines)
    )
    return lines[start:end]


def _step_version(step: list[str]) -> str | None:
    """The `version` its `with:` gives. One under another key, such as `env:`, isn't uv's."""
    for index, line in enumerate(step):
        found = STEP_VERSION.match(line)
        if found is not None and WITH.match(step[_above(step, index)]) is not None:
            return found["version"]
    return None


def _above(lines: list[str], index: int) -> int:
    """Where the line that holds the one at `index` is: the nearest before it that's less deep."""
    depth = _indent(lines[index])
    return next((at for at in range(index, -1, -1) if _indent(lines[at]) < depth), index)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _read(path: Path, root: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        name = path.relative_to(root).as_posix()
        raise CouldntCheckError(f"{name} can't be read: {type(error).__name__}") from error
