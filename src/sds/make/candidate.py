"""A candidate: what Make made, which isn't live (D-121).

It holds the candidate's commit and the commit it's built on, its base, or neither; and its
statement: each act Release will do that isn't a file, as a kind and an item from what a proposal
version may touch, so Verify asks `WhatItMayTouch.covers` of each. The files are the commit's, so
the statement never names one. It holds at least one of the two: making nothing is Make's
nothing-needed line (rule 6), never an empty candidate.

Its fingerprint is derived from its content each time and never stored (rule 27). The encoding it
hashes is JSON of one object with the keys `commit`, `base`, and `statement`, in that order; a
missing commit and base are each null; the statement is a list of `[kind, item]`, each kind by its
value, sorted by kind and then by item, since the order Make finds them in isn't part of what
Release does; no space between tokens; characters other than ASCII written as they are; and the
result as UTF-8.

No refusal here repeats what it refused (rules 23 and 30).
"""

import json
from dataclasses import dataclass, replace

from sds.identity_and_secrets.values import Fingerprint, fingerprint_of
from sds.modules.github.repository import COMMIT
from sds.propose.what_it_may_touch import ItemKind, check_text


class CandidateRefusedError(ValueError):
    """A candidate that can't be made. The message names why, and never repeats what was given."""


@dataclass(frozen=True, kw_only=True)
class Candidate:
    """The statement is in the order Make gives it; only the fingerprint puts it in order."""

    commit: str | None = None
    base: str | None = None
    statement: tuple[tuple[ItemKind, str], ...] = ()

    def __post_init__(self) -> None:
        if (self.commit is None) != (self.base is None):
            raise CandidateRefusedError("a candidate has a commit and its base, or neither")
        if self.commit is not None:
            _check_commit(self.commit, "commit")
            _check_commit(self.base, "base")
            if self.commit == self.base:
                raise CandidateRefusedError("a candidate's commit is its own base")
        _check_statement(self.statement)
        if self.commit is None and not self.statement:
            raise CandidateRefusedError("a candidate holds a commit, a statement, or both")

    def content(self) -> dict[str, object]:
        """What the record keeps: the statement in the order Make gives it."""
        return {
            "commit": self.commit,
            "base": self.base,
            "statement": [[kind.value, item] for kind, item in self.statement],
        }

    def encoding(self) -> str:
        in_order = replace(self, statement=tuple(sorted(self.statement, key=_by_kind_then_item)))
        content = in_order.content()
        return json.dumps(content, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

    def fingerprint(self) -> Fingerprint:
        return fingerprint_of(self.encoding())


def _by_kind_then_item(entry: tuple[ItemKind, str]) -> tuple[str, str]:
    kind, item = entry
    return kind.value, item


def _check_commit(commit: object, what: str) -> None:
    if type(commit) is not str or COMMIT.fullmatch(commit) is None:
        raise CandidateRefusedError(f"a candidate's {what} is 40 lowercase hex characters")


def _check_statement(statement: object) -> None:
    if type(statement) is not tuple:
        raise CandidateRefusedError("a candidate's statement isn't a list")
    for number, entry in enumerate(statement, start=1):
        _check_item(entry, f"a candidate's statement, item {number},")
    if len(set(statement)) != len(statement):
        raise CandidateRefusedError("a candidate's statement names an item twice")


def _check_item(entry: object, what: str) -> None:
    if type(entry) is not tuple or len(entry) != 2:
        raise CandidateRefusedError(f"{what} isn't a kind and an item")
    kind, item = entry
    if type(kind) is not ItemKind:
        raise CandidateRefusedError(f"{what} isn't of a declared kind")
    if kind is ItemKind.FILE_PATH:
        raise CandidateRefusedError(f"{what} names a file: the files are the commit's")
    try:
        check_text(item, f"{what} {kind.value},")
    except ValueError as error:
        # `check_text` names the part and never repeats the text.
        raise CandidateRefusedError(str(error)) from None
