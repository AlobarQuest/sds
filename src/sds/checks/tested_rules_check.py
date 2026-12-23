"""Check that every rule has a test, or an entry on the list of rules with no test yet.

The rules are the model's and the house rules (`rule_names`). A test is found by its name, in the
file's own functions; whether it runs and passes is the tests check's to say. A listed rule may
have tests too, because some can be written before the piece of work that brings the rest.
"""

import ast
import tomllib
from pathlib import Path
from typing import Any

from sds.checks.rule_names import EVERY_RULE, Rule, rule_of
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tree import text_of

LIST = Path("src/sds/checks/rules_without_tests.toml")
TESTS = Path("tests")
TABLES = {"rule": False, "house_rule": True}
KEYS = {"number", "brought_by"}
# Rule 8 says that the house rules aren't the client's choice, so their tests hold it: it needs no
# test of its own while every house rule has one.
HELD_BY_THE_HOUSE_RULES = Rule(8)


def check_rule_tests(root: Path) -> Found:
    listed = read_rules_without_tests(root)
    tested = _tested(root)
    if all(rule in tested for rule in EVERY_RULE if rule.house):
        tested.add(HELD_BY_THE_HOUSE_RULES)
    problems = tuple(
        f"{rule} has no test, and isn't on {LIST}"
        for rule in EVERY_RULE
        if rule not in tested and rule not in listed
    )
    notes = (
        f"rules on the no test yet list: {len(listed)}",
        *(f"  {rule}: brought by {brought_by}" for rule, brought_by in listed.items()),
    )
    return Found(len(EVERY_RULE), "rules", problems, notes=notes)


def _tested(root: Path) -> set[Rule]:
    files = sorted(path.relative_to(root) for path in (root / TESTS).rglob("*.py"))
    if not files:
        raise CouldntCheckError(f"there is no Python file in {TESTS}")
    tested = set()
    for path in files:
        if path.match("test_rule_*.py") or path.match("test_house_rule_*.py"):
            names = _functions(path, text_of(root, path))
            tested |= {rule_of(f"{path.as_posix()}::{name}") for name in names}
    return tested - {None}


def _functions(path: Path, source: str) -> list[str]:
    try:
        body = ast.parse(source).body
    except (SyntaxError, ValueError) as error:
        raise CouldntCheckError(f"{path} can't be read as Python: {error}") from error
    return [node.name for node in body if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)]


def read_rules_without_tests(root: Path) -> dict[Rule, str]:
    """Each listed rule, and what brings its test."""
    try:
        contents = tomllib.loads(text_of(root, LIST))
    except tomllib.TOMLDecodeError as error:
        raise CouldntCheckError(f"{LIST} isn't a list of rules: {error}") from error
    if unknown := sorted(set(contents) - set(TABLES)):
        raise _refused(f"it holds {unknown}")
    listed: dict[Rule, str] = {}
    for table, house in TABLES.items():
        entries = contents.get(table, [])
        if not isinstance(entries, list):
            raise _refused(f"{table} isn't a list of entries")
        for values in entries:
            rule, brought_by = _entry(table, house, values)
            if rule in listed:
                raise _refused(f"{rule} is listed twice")
            listed[rule] = brought_by
    return listed


def _entry(table: str, house: bool, values: Any) -> tuple[Rule, str]:
    if not isinstance(values, dict) or set(values) != KEYS:
        raise _refused(f"an entry of {table} doesn't hold exactly {sorted(KEYS)}")
    number, brought_by = values["number"], values["brought_by"]
    if type(number) is not int or Rule(number, house) not in EVERY_RULE:
        raise _refused(f"an entry of {table} has the number {number!r}, which isn't one's")
    rule = Rule(number, house)
    if not isinstance(brought_by, str) or not brought_by.strip():
        raise _refused(f"{rule} doesn't say what brings its test")
    return rule, brought_by


def _refused(reason: str) -> CouldntCheckError:
    return CouldntCheckError(f"{LIST} can't be read as written: {reason}")
