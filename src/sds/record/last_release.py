"""What the last release reads from a record, and the check that this code writes nothing else.

SDS can go back one release. The record stays as the newer release left it, so whatever this code
adds to it, the last release has to read (rule 29). So a new kind of entry, or a new field in one,
is read one release before it's written.

`last_release.toml` is the list: the commit of the last release, the newest one a server was
deployed from; its last migration; and each kind of entry it reads, with its fields. A field inside
another is given with a dot, as `dependency.name`. `docs/operations/release-of-sds.md` says when a
release writes it again, with

    .venv/bin/python -m sds.record.last_release <the commit>

`check_the_last_release` holds this code to the list. It fails on:

- a field of an entry's body that this code writes and the list doesn't have. What's written is
  read off the samples, each of which is written as the record writes it, and a test holds that
  they fill every part of every kind;
- a kind the list doesn't have, made anywhere in `src/sds/` but in `READERS`, the two files of the
  record that make each kind it reads: from its row, and as its sample;
- a last migration that isn't the last release's, or the next one. The instance starts on a record
  one migration ahead, and no more (`sds.record.migrate.Standing`).

It doesn't see a new value in a field the last release reads, such as a new stage or a new answer.
The last release can't read that either, so a person sees that it's read one release before it's
written.

A field that's read and not written yet is in no sample, so its body goes in `READ_AHEAD`, by its
kind's name, and comes off once the code writes it. It holds nothing while every field is written.
An onboarding proposed is named by its body's fingerprint, so its row is given that name.
"""

import ast
import sys
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.checks.result import Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.members_and_directives.onboarding_proposal import fingerprint_of_content
from sds.orchestrator.entries import Entry
from sds.record.bodies import KINDS, MEMBER_KINDS
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.migrate import last_migration, number_of
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.rows import rows_for
from sds.record.samples import about_member, every_kind, take_overs_proposed, with_every_part

CHECK: Final = "the last release reads what this code writes"
LIST: Final = Path(__file__).with_name("last_release.toml")
CODE: Final = Path(__file__).parents[1]
READERS: Final = ("record/bodies.py", "record/samples.py")
MEMBER: Final = MemberName("client", "member")
READ_AHEAD: Final[tuple[tuple[str, Mapping[str, object]], ...]] = tuple(
    (OnboardingProposed.__name__, body) for body in take_overs_proposed()
)

Fields = Mapping[str, frozenset[str]]


@dataclass(frozen=True)
class LastRelease:
    commit: str
    migration: str
    reads: Fields


def samples() -> tuple:
    """Each kind of entry, with every part of it filled in one of them."""
    return (*every_kind("work"), *about_member(MEMBER), *with_every_part("work", MEMBER))


def written() -> Fields:
    """The fields of each kind's body, as this code writes it."""
    return _by_kind(
        (type(entry).__name__, rows_for(entry).row_of(entry)["body"]) for entry in samples()
    )


def entry_ahead(kind: str, body: Mapping[str, object]) -> Entry | MemberEntry:
    """The entry of `kind` that its reader makes of `body`. Raises `UnreadableEntryError` when the
    reader doesn't take it."""
    entry = next(entry for entry in samples() if type(entry).__name__ == kind)
    rows = rows_for(entry)
    row = rows.row_of(entry) | {"number": 0, "body": dict(body)}
    if type(entry) is OnboardingProposed:
        row["name"] = fingerprint_of_content(body).sha256
    return rows.entry_of(row)


def read(ahead: Iterable[tuple[str, Mapping[str, object]]] = READ_AHEAD) -> Fields:
    """The fields of each kind's body that this code reads: what it writes, and each body in
    `ahead`, which its reader has to take, or it raises `UnreadableEntryError`."""
    ahead = tuple(ahead)
    for kind, body in ahead:
        entry_ahead(kind, body)
    held = written()
    more = _by_kind(ahead)
    return {kind: held[kind] | more.get(kind, frozenset()) for kind in held}


def the_last_release(path: Path = LIST) -> LastRelease:
    held = tomllib.loads(path.read_text())
    reads = {kind: frozenset(fields) for kind, fields in held["reads"].items()}
    return LastRelease(held["commit"], held["migration"], reads)


def check_the_last_release(
    last: LastRelease,
    writes: Fields | None = None,
    migration: str | None = None,
    code: Path = CODE,
) -> Result:
    """Only a test gives what's written, the last migration, or the folder of the code."""
    return run_check(
        CHECK,
        lambda: _check(
            last, written() if writes is None else writes, migration or last_migration(), code
        ),
    )


def _check(last: LastRelease, writes: Fields, migration: str, code: Path) -> Found:
    new = {kind for kind in writes if kind not in last.reads}
    problems = [
        f"{kind}.{field} is written, and the last release doesn't read it"
        for kind, fields in writes.items()
        if kind not in new
        for field in sorted(fields - last.reads[kind])
    ]
    problems += [
        f"{path.relative_to(code)} writes {kind}, which the last release doesn't read"
        for path, kind in _made_in(code, new)
    ]
    was, is_now = number_of(last.migration), number_of(migration)
    if was is None or is_now is None:
        raise CouldntCheckError("a migration's name doesn't start with its number")
    if is_now not in (was, was + 1):
        problems.append(f"{migration} isn't the last release's last migration, or the next one")
    return Found(len(writes), "kinds of entry", tuple(problems))


def _made_in(code: Path, kinds: set[str]) -> list[tuple[Path, str]]:
    """Where the code, outside `READERS`, makes an entry of one of `kinds`, by its class or by a
    method of it."""
    readers = {code / path for path in READERS}
    found = set()
    for path in sorted(code.rglob("*.py")) if kinds else ():
        if path in readers:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call):
                found |= {(path, kind) for kind in kinds & _names_in(node.func)}
    return sorted(found)


def _names_in(called: ast.expr) -> set[str]:
    """Each part of the dotted name that's called."""
    names = set()
    while isinstance(called, ast.Attribute):
        names.add(called.attr)
        called = called.value
    return names | ({called.id} if isinstance(called, ast.Name) else set())


def _by_kind(bodies: Iterable[tuple[str, object]]) -> Fields:
    found: dict[str, frozenset[str]] = {}
    for kind, body in bodies:
        found[kind] = found.get(kind, frozenset()) | _fields_of(body)
    return found


def _fields_of(value: object, inside: str = "") -> frozenset[str]:
    if isinstance(value, Mapping):
        names = {f"{inside}{name}": held for name, held in value.items()}
        return frozenset(names).union(
            *(_fields_of(held, f"{name}.") for name, held in names.items())
        )
    if isinstance(value, list):
        return frozenset().union(*(_fields_of(held, inside) for held in value))
    return frozenset()


def the_list(commit: str) -> str:
    """The list's text, for a release from `commit` of the code as it is here."""
    fields = read()
    lines = [
        "# What the last release reads from a record. `sds.record.last_release` writes it, never a",
        "# person, and `docs/operations/release-of-sds.md` says when.",
        f'commit = "{commit}"',
        f'migration = "{last_migration()}"',
        "",
        "[reads]",
    ]
    for kind in (*KINDS, *MEMBER_KINDS):
        held = sorted(fields[kind.__name__])
        lines.append(f"{kind.__name__} = [" + "".join(f'\n    "{each}",' for each in held))
        lines[-1] += "\n]" if held else "]"
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    LIST.write_text(the_list(sys.argv[1]))
