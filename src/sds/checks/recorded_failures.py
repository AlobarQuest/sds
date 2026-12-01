"""The list of rule tests that can't pass yet, each with the finding or the step that fixes it.

An entry names one test by its full pytest id. Only a rule's test can be listed:
`tests/<area>/<any sub-directories>/test_rule_<n>.py::test_rule_<n>_<what it proves>`, where the
area is the first directory under `tests/`, and there may be no sub-directories. How a
listed test's run is judged is in `pytest_check`.
"""

import re
import tomllib
from pathlib import Path
from typing import Any

from sds.checks.areas import AREAS
from sds.checks.run_check import CouldntCheckError
from sds.checks.tree import text_of

LIST = Path("src/sds/checks/recorded_failures.toml")
# Copies of facts whose home is in sds-hq: the model's rules and Phase 2's steps.
RULES = range(1, 38)
STEPS = range(1, 7)
# The orchestrator's contract names a rule's test this way: the number in the file and the name.
# Each directory is a name of word characters, so a path can't be absolute, empty, or step up.
RULE_TEST = re.compile(
    r"tests/(?P<area>\w+)/(?:\w+/)*test_rule_(?P<file>[1-9]\d*)\.py"
    r"::test_rule_(?P<name>[1-9]\d*)_\w+(?:\[[^\n]+\])?",
    re.ASCII,
)
FINDING = re.compile(r"[A-Z]+-\d+", re.ASCII)
KEYS = {"test", "finding", "step", "area"}


def read_recorded_failures(root: Path) -> dict[str, str]:
    """Each listed test, and what fixes it."""
    try:
        contents = tomllib.loads(text_of(root, LIST))
    except tomllib.TOMLDecodeError as error:
        raise CouldntCheckError(f"{LIST} isn't a list of recorded failures: {error}") from error
    entries = contents.pop("failure", [])
    if contents:
        raise _refused(f"it holds {sorted(contents)}")
    if not isinstance(entries, list):
        raise _refused("failure is a list of entries")
    listed: dict[str, str] = {}
    for number, values in enumerate(entries, start=1):
        test, fix = _entry(number, values)
        if test in listed:
            raise _refused(f"{test} is listed twice")
        listed[test] = fix
    return listed


def _entry(number: int, values: Any) -> tuple[str, str]:
    if not isinstance(values, dict):
        raise _refused(f"entry {number} isn't a table")
    test = values.get("test")
    if test is None:
        raise _refused(f"entry {number} has no test")
    name = _text(f"entry {number}", "test", test)
    if not is_a_rule_test(name):
        raise _refused(
            f"{name} isn't one rule's test, named as tests/<area>/<any sub-directories>/"
            f"test_rule_<n>.py::test_rule_<n>_<what it proves>"
        )
    if unknown := sorted(set(values) - KEYS):
        raise _refused(f"{name} has an unknown key: {', '.join(unknown)}")
    return name, _fix(name, values)


def _fix(name: str, values: dict[str, Any]) -> str:
    has = {key for key in ("finding", "step", "area") if key in values}
    if has == {"finding"}:
        finding = _text(name, "finding", values["finding"])
        if not FINDING.fullmatch(finding):
            raise _refused(f"{name} names {finding}, which isn't a finding's id")
        return f"finding {finding}"
    if has == {"step", "area"}:
        return _step(name, values["step"], values["area"])
    if not has:
        raise _refused(f"{name} names nothing that fixes it: a finding, or a step and its area")
    if "finding" in has:
        raise _refused(f"{name} names a finding and a step; it names one")
    if "step" in has:
        raise _refused(f"{name} names a step without its area")
    raise _refused(f"{name} names an area without its step")


def _step(name: str, step: Any, area: Any) -> str:
    if type(step) is not int or step not in STEPS:
        raise _refused(f"{name} names step {step}; Phase 2's steps are 1 to 6")
    area = _text(name, "area", area)
    if area not in {each.name for each in AREAS}:
        raise _refused(f"{name} names {area}, which isn't an area")
    return f"step {step}, at {area}"


def _text(name: str, key: str, value: Any) -> str:
    if not isinstance(value, str):
        raise _refused(f"{name} has a {key} that isn't text")
    if not value.strip():
        raise _refused(f"{name} has an empty {key}")
    return value


def is_a_rule_test(test: str) -> bool:
    match = RULE_TEST.fullmatch(test)
    if match is None:
        return False
    in_an_area = match["area"] in {area.directory for area in AREAS}
    return in_an_area and match["file"] == match["name"] and int(match["file"]) in RULES


def _refused(reason: str) -> CouldntCheckError:
    return CouldntCheckError(f"{LIST} can't be read as written: {reason}")
