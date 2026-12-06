"""Check that the Python dependencies an instance runs are pinned by version and by hash (rule 33).

`pyproject.toml` must pin each direct requirement to one version with `==`; extras and a marker
are allowed. The direct requirements are `[project].dependencies`, every list under
`[project.optional-dependencies]`, and every list under `[dependency-groups]`. Every dependency
`uv.lock` holds must come from a registry and have an sdist or a wheel, each with a sha256 hash;
only the project's own entry, under its name with an editable or virtual source of `.`, is left
out. Each direct requirement's version must be one the lock holds for that name, compared as PEP
503 normalizes names.

The files are read as TOML; no tool is run. A file that's missing, can't be read, or isn't valid
TOML, a lock of a version other than 1, and a table of another shape are couldn't check. So are a
missing `[project].dependencies` and a `[project].dynamic` that names `dependencies` or
`optional-dependencies`, since the requirements are then outside `pyproject.toml`; a missing
`[project.optional-dependencies]` or `[dependency-groups]` holds none. A finding names the file
and the dependency or the requirement, never a hash or a requirement's text.
"""

import re
import tomllib
from pathlib import Path
from typing import Any, Final

from sds.checks.run_check import CouldntCheckError, Found

THINGS = "locked dependencies and direct requirements"
PROJECT_FILE = "pyproject.toml"
LOCK_FILE = "uv.lock"
# uv's name for the key of the lock's entries; the one place it's written.
ENTRIES_KEY: Final = "package"
LOCK_VERSION = 1
# The sources uv gives the project's own lock entry.
PROJECT_SOURCES: Final = ({"editable": "."}, {"virtual": "."})
# The `[project]` keys that hold requirements, which `[project].dynamic` may name.
REQUIREMENT_KEYS: Final = ("dependencies", "optional-dependencies")
NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
# A name, its extras, `==` and one version with no wildcard, and a marker after `;`.
PINNED = re.compile(
    rf"\s*(?P<name>{NAME})\s*(?:\[[\w\s,.-]*\])?\s*==\s*(?P<version>[A-Za-z0-9][\w.+!-]*)\s*(?:;.*)?",
    re.ASCII | re.DOTALL,
)
LEADING_NAME = re.compile(rf"\s*({NAME})", re.ASCII)
SHA256 = re.compile(r"sha256:[0-9a-f]{64}")


def check_pins(root: Path) -> Found:
    project = _read(root, PROJECT_FILE)
    lock = _read(root, LOCK_FILE)
    table = _expect(project.get("project"), PROJECT_FILE, "[project]", dict)
    project_name = _normalized(_expect(table.get("name"), PROJECT_FILE, "[project].name", str))
    requirements = _requirements(project, table)
    locked: dict[str, set[str]] = {}
    problems: list[str] = []
    examined = 0
    for at, entry in enumerate(_entries(lock)):
        key = f"{ENTRIES_KEY}[{at}]"
        name = _expect(entry.get("name"), LOCK_FILE, f"{key}.name", str)
        if _normalized(name) == project_name and entry.get("source") in PROJECT_SOURCES:
            continue
        version = _expect(entry.get("version"), LOCK_FILE, f"{key}.version", str)
        examined += 1
        locked.setdefault(_normalized(name), set()).add(version)
        problems += _entry_problems(entry, key, f"{name} {version}")
    for list_key, at, text in requirements:
        problems += _requirement_problems(list_key, at, text, locked)
    return Found(examined + len(requirements), THINGS, tuple(problems))


def _read(root: Path, name: str) -> dict[str, Any]:
    try:
        return tomllib.loads((root / name).read_bytes().decode("utf-8"))
    except FileNotFoundError as error:
        raise CouldntCheckError(f"{name} is missing") from error
    except OSError as error:
        raise CouldntCheckError(f"{name} can't be read: {type(error).__name__}") from error
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise CouldntCheckError(f"{name} isn't valid TOML: {type(error).__name__}") from error


def _expect[T](value: object, file: str, key: str, kind: type[T]) -> T:
    if not isinstance(value, kind):
        raise CouldntCheckError(f"{file}: {key} isn't the shape the check reads")
    return value


def _normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirements(project: dict[str, Any], table: dict[str, Any]) -> list[tuple[str, int, str]]:
    """Each direct requirement, with the key of its list and its place there, from 1."""
    dynamic = _expect(table.get("dynamic", []), PROJECT_FILE, "[project].dynamic", list)
    for key in REQUIREMENT_KEYS:
        if key in dynamic:
            raise CouldntCheckError(
                f"{PROJECT_FILE}: [project].dynamic names {key}, so they aren't in {PROJECT_FILE}"
            )
    if "dependencies" not in table:
        raise CouldntCheckError(f"{PROJECT_FILE}: [project].dependencies is missing")
    lists = {"[project].dependencies": table["dependencies"]}
    for outer, values in (
        ("[project.optional-dependencies]", table.get("optional-dependencies", {})),
        ("[dependency-groups]", project.get("dependency-groups", {})),
    ):
        named = _expect(values, PROJECT_FILE, outer, dict)
        lists |= {f"{outer}.{name}": texts for name, texts in named.items()}
    found = []
    for key, texts in lists.items():
        for at, text in enumerate(_expect(texts, PROJECT_FILE, key, list), start=1):
            found.append((key, at, _expect(text, PROJECT_FILE, key, str)))
    return found


def _entries(lock: dict[str, Any]) -> list[dict[str, Any]]:
    version = lock.get("version")
    if version is None:
        raise CouldntCheckError(f"{LOCK_FILE} has no version")
    if type(version) is not int or version != LOCK_VERSION:
        raise CouldntCheckError(
            f"{LOCK_FILE} is version {version!r}, and the check reads only version {LOCK_VERSION}"
        )
    entries = _expect(lock.get(ENTRIES_KEY), LOCK_FILE, ENTRIES_KEY, list)
    return [
        _expect(entry, LOCK_FILE, f"{ENTRIES_KEY}[{at}]", dict) for at, entry in enumerate(entries)
    ]


def _entry_problems(entry: dict[str, Any], key: str, named: str) -> list[str]:
    source = _expect(entry.get("source"), LOCK_FILE, f"{key}.source", dict)
    sdist = entry.get("sdist")
    if sdist is not None:
        _expect(sdist, LOCK_FILE, f"{key}.sdist", dict)
    wheels = _expect(entry.get("wheels", []), LOCK_FILE, f"{key}.wheels", list)
    for wheel in wheels:
        _expect(wheel, LOCK_FILE, f"{key}.wheels", dict)
    problems = []
    if set(source) != {"registry"} or not isinstance(source["registry"], str):
        problems.append(f"{LOCK_FILE}: {named} isn't from a registry")
    if sdist is None and not wheels:
        problems.append(f"{LOCK_FILE}: {named} has no sdist or wheel")
    if sdist is not None and not _hashed(sdist):
        problems.append(f"{LOCK_FILE}: {named} has an sdist without a sha256 hash")
    unhashed = sum(not _hashed(wheel) for wheel in wheels)
    if unhashed:
        wheel_count = "a wheel" if unhashed == 1 else f"{unhashed} wheels"
        problems.append(f"{LOCK_FILE}: {named} has {wheel_count} without a sha256 hash")
    return problems


def _hashed(artifact: dict[str, Any]) -> bool:
    value = artifact.get("hash")
    return isinstance(value, str) and SHA256.fullmatch(value) is not None


def _requirement_problems(key: str, at: int, text: str, locked: dict[str, set[str]]) -> list[str]:
    pinned = PINNED.fullmatch(text)
    if pinned is None:
        leading = LEADING_NAME.match(text)
        named = leading[1] if leading else f"requirement {at}"
        return [f"{PROJECT_FILE}: {named} in {key} isn't pinned to one version with =="]
    name, version = pinned["name"], pinned["version"]
    versions = locked.get(_normalized(name))
    if not versions:
        return [f"{PROJECT_FILE}: {name} is pinned to {version}, but {LOCK_FILE} doesn't hold it"]
    if version not in versions:
        held = ", ".join(sorted(versions))
        return [f"{PROJECT_FILE}: {name} is pinned to {version}, but {LOCK_FILE} holds {held}"]
    return []
