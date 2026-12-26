"""What a work is called where a person reads it: what it does, in a few plain words, worked out
from its entries each time it's read and never stored. Its name in the record stays its name.

Work a reported fact started is named by its latest proposal version's dependency, or, when it has
none, by its kind of change. A request is named by the client's own words, cut at `MOST_WORDS`
characters. A rotation names its secret. Work that says none of these is named by its member. Work
that comes again and again, such as a backup, is told apart by the day it began, in UTC.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC
from types import MappingProxyType
from typing import Final

from sds.members_and_directives.kinds_of_change import (
    BACKUP,
    RESTART,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.orchestrator.entries import Entry, Happened, Proposed, Requested, SecretToRotate
from sds.propose.dependency import Dependency

MOST_WORDS: Final = 100
_NO_DEPENDENCY_YET: Final[Mapping[str, str]] = MappingProxyType(
    {
        WITHIN_ITS_MAJOR_VERSION.name: "Update a dependency of",
        TO_A_NEW_MAJOR_VERSION.name: "Update a dependency to a new major version on",
        SECURITY_PATCH.name: "Patch a security problem in",
        RESTART.name: "Restart the app of",
        BACKUP.name: "Back up the databases of",
    }
)


def title_of(entries: Sequence[Entry]) -> str:
    first = entries[0] if entries else None
    if isinstance(first, Requested):
        return f"Request for {first.member}: {_cut(first.text)}"
    if isinstance(first, SecretToRotate):
        return f"Replace SDS's own secret {first.secret}, {_day(first)}"
    if isinstance(first, Happened):
        return _of_a_fact(first, _dependency_in(entries))
    return "Work"


def _of_a_fact(first: Happened, dependency: Dependency | None) -> str:
    if dependency is None:
        return f"{_NO_DEPENDENCY_YET.get(first.kind, 'Work on')} {first.member}, {_day(first)}"
    does = "Patch" if first.kind == SECURITY_PATCH.name else "Update"
    moved = f"{dependency.name} from {dependency.old} to {dependency.new}"
    return f"{does} {moved} on {first.member}"


def _day(first: Entry) -> str:
    began = first.at.astimezone(UTC)
    return f"{began.day} {began:%B %Y}"


def _dependency_in(entries: Sequence[Entry]) -> Dependency | None:
    versions = [entry.version for entry in entries if isinstance(entry, Proposed)]
    return versions[-1].dependency if versions else None


def _cut(text: str) -> str:
    """The words on one line, with no full stop at the end, cut after a whole word if it can be."""
    line = " ".join(text.split()).rstrip(".")
    if len(line) <= MOST_WORDS:
        return line
    return f"{line[:MOST_WORDS].rsplit(' ', 1)[0]}…"
