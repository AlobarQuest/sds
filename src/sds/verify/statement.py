"""Verify's check that a candidate's statement names only what its proposal version may touch, and
a setting only with its value in that version.

Each item the statement names is asked of `WhatItMayTouch.covers`. An item not on the list fails
the check; an item on the list the statement doesn't name doesn't, since the list bounds what may
be touched, not what must be. A setting on the list that the statement names fails it too unless
the version's settings hold a value under its name (D-160): the client approved that value, so a
setting with none has nothing approved to set. An item off the list is counted once, as off it.
A database is compared only with the list. A candidate's statement holds only items `covers`
answers, so this check has no couldn't-check branch of its own (D-121). No reason repeats an item
(rule 23): each problem is a count.
"""

from enum import Enum
from typing import NoReturn

from sds.checks.result import Result
from sds.checks.run_check import Found, run_check
from sds.make.candidate import Candidate
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind

CHECK = "the candidate's statement names only what it may touch"
OFF_THE_LIST = "statement items that aren't on what it may touch"
NO_VALUE = "statement settings on the list whose value isn't in the proposal version"


class NoStatement(Enum):
    """The candidate's statement is empty. It's not a result, so it's never passed."""

    EMPTY = "no statement check applies: the candidate names no act that isn't a file"

    def __bool__(self) -> NoReturn:
        raise TypeError("the candidate names no act that isn't a file; compare this with `is`")


def check_statement(approved: ProposalVersion, candidate: Candidate) -> Result | NoStatement:
    """Whether every item the candidate's statement names is on what `approved` may touch, and
    every setting it names has its value in `approved`.

    A candidate with an empty statement gives `NoStatement.EMPTY` and compares nothing. Arguments
    of the wrong type are the caller's mistake, and are refused with `ValueError`.
    """
    if type(approved) is not ProposalVersion:
        raise ValueError("what is approved isn't a proposal version")
    if type(candidate) is not Candidate:
        raise ValueError("what Make made isn't a candidate")
    if not candidate.statement:
        return NoStatement.EMPTY
    return run_check(CHECK, lambda: _compare(approved, candidate.statement))


def _compare(approved: ProposalVersion, statement: tuple[tuple[ItemKind, str], ...]) -> Found:
    may_touch = approved.may_touch
    approved_acts = sum(1 for kind, _ in may_touch.items if kind is not ItemKind.FILE_PATH)
    things = f"statement items, against {approved_acts} approved settings and databases"
    valued = {setting.name for setting in approved.settings}
    on_list = [(kind, item) for kind, item in statement if may_touch.covers(kind, item)]
    counts = (
        (OFF_THE_LIST, len(statement) - len(on_list)),
        (
            NO_VALUE,
            sum(1 for kind, item in on_list if kind is ItemKind.SETTING and item not in valued),
        ),
    )
    problems = tuple(f"{what}: {count}" for what, count in counts if count)
    return Found(len(statement), things, problems)
