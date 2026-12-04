"""Verify's check that a candidate's statement names only what its proposal version may touch.

Each item the statement names is asked of `WhatItMayTouch.covers`. An item not on the list fails
the check; an item on the list the statement doesn't name doesn't, since the list bounds what may
be touched, not what must be. A candidate's statement holds only items `covers` answers, so this
check has no couldn't-check branch of its own (D-121). No reason repeats an item (rule 23).
"""

from enum import Enum
from typing import NoReturn

from sds.checks.result import Result
from sds.checks.run_check import Found, run_check
from sds.make.candidate import Candidate
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch

CHECK = "the candidate's statement names only what it may touch"


class NoStatement(Enum):
    """The candidate's statement is empty. It's not a result, so it's never passed."""

    EMPTY = "no statement check applies: the candidate names no act that isn't a file"

    def __bool__(self) -> NoReturn:
        raise TypeError("the candidate names no act that isn't a file; compare this with `is`")


def check_statement(approved: WhatItMayTouch, candidate: Candidate) -> Result | NoStatement:
    """Whether every item the candidate's statement names is on `approved`.

    A candidate with an empty statement gives `NoStatement.EMPTY` and compares nothing. Arguments
    of the wrong type are the caller's mistake, and are refused with `ValueError`.
    """
    if type(approved) is not WhatItMayTouch:
        raise ValueError("what is approved isn't what it may touch")
    if type(candidate) is not Candidate:
        raise ValueError("what Make made isn't a candidate")
    if not candidate.statement:
        return NoStatement.EMPTY
    return run_check(CHECK, lambda: _compare(approved, candidate.statement))


def _compare(approved: WhatItMayTouch, statement: tuple[tuple[ItemKind, str], ...]) -> Found:
    approved_acts = sum(1 for kind, _ in approved.items if kind is not ItemKind.FILE_PATH)
    things = f"statement items, against {approved_acts} approved settings and databases"
    off_list = sum(1 for kind, item in statement if not approved.covers(kind, item))
    problems: tuple[str, ...] = ()
    if off_list:
        problems = (f"statement items that aren't on what it may touch: {off_list}",)
    return Found(len(statement), things, problems)
