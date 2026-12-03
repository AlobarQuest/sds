"""What a proposal version may touch: a list, each entry of a closed set of kinds, naming its item.

Verify compares a candidate against the list; `covers` is the one place that says whether an item is
on it. `entry_of` is the one reader of an entry as the record stores it and a model's draft gives
it. No refusal here repeats the text it refused (rules 23 and 30).
"""

from dataclasses import dataclass
from enum import Enum


class ItemKind(Enum):
    """The closed set. A value is in a proposal version's stored content, so it never changes."""

    FILE_PATH = "a file path in the member"
    SETTING = "a named setting"
    DATABASE = "a database"


class EntryRefusedError(ValueError):
    """An entry that can't be read. The message names why, and never repeats the entry."""


class UndeclaredKindError(EntryRefusedError):
    """An entry whose kind isn't one of `ItemKind`."""


def kind_named(value: object) -> ItemKind:
    """The kind whose value is `value`. The refusal doesn't repeat it."""
    kind = next((kind for kind in ItemKind if kind.value == value), None)
    if kind is None:
        raise UndeclaredKindError("what it may touch has a kind that isn't declared")
    return kind


def entry_of(value: object) -> tuple[ItemKind, str]:
    """An entry written as JSON holds it: `[kind, item]`, the kind by its value. The list checks the
    item when it's made."""
    if type(value) is not list or len(value) != 2 or any(type(part) is not str for part in value):
        raise EntryRefusedError(
            "what it may touch has an entry that isn't a kind and an item, as two texts"
        )
    kind, item = value
    return kind_named(kind), item


def check_text(text: object, what: str) -> None:
    """Non-blank text that UTF-8 can encode, as a proposal version's fingerprint states."""
    if type(text) is not str or not text.strip():
        raise ValueError(f"{what} is blank or isn't text")
    try:
        text.encode()
    except UnicodeEncodeError:
        # The error holds the whole text.
        raise ValueError(f"{what} isn't text that UTF-8 can encode") from None


def check_path(path: str, what: str) -> None:
    """POSIX, relative to the member's root. A path that ends in `/` names a folder."""
    if path.startswith("/"):
        raise ValueError(f"{what} is an absolute path")
    segments = path.removesuffix("/").split("/")
    if "" in segments:
        raise ValueError(f"{what} has an empty segment")
    if "." in segments or ".." in segments:
        raise ValueError(f"{what} has a . or .. segment")


@dataclass(frozen=True)
class WhatItMayTouch:
    """In the order the proposal gives it. A file and a folder of one name are two entries.

    Only an entry given twice is a duplicate: a folder and a path under it are both kept.
    """

    items: tuple[tuple[ItemKind, str], ...]

    def __post_init__(self) -> None:
        if type(self.items) is not tuple or not self.items:
            raise ValueError("what it may touch isn't a list with at least one entry")
        for number, entry in enumerate(self.items, start=1):
            _check_entry(entry, f"what it may touch, entry {number}")
        if len(set(self.items)) != len(self.items):
            raise ValueError("what it may touch has an entry twice")

    @property
    def count(self) -> int:
        """How many items it names. Each entry is one item, and a folder is one entry."""
        return len(self.items)

    def covers(self, kind: ItemKind, item: str) -> bool:
        """Whether `item` of `kind` is on the list. A folder covers what's under it.

        A query the list itself would refuse is refused, never answered "not covered".
        """
        _check_entry((kind, item), "what is asked about")
        for listed_kind, listed in self.items:
            if listed_kind is not kind:
                continue
            if listed == item or (kind is ItemKind.FILE_PATH and _is_under(item, listed)):
                return True
        return False


def _check_entry(entry: object, what: str) -> None:
    if type(entry) is not tuple or len(entry) != 2:
        raise ValueError(f"{what} isn't a kind and an item")
    kind, item = entry
    if type(kind) is not ItemKind:
        raise ValueError(f"{what} isn't of a declared kind")
    check_text(item, f"{what}, {kind.value},")
    if kind is ItemKind.FILE_PATH:
        check_path(item, f"{what}, {kind.value},")


def _is_under(path: str, folder: str) -> bool:
    return folder.endswith("/") and path.startswith(folder)
