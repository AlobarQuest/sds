"""Verify's check that a candidate touches only the files its proposal version may touch.

It compares files only. A setting or a database on the list never covers a file, and this check
never answers for a touch on a setting or a database. No reason repeats a path (rule 23).
"""

from sds.checks.result import Result
from sds.checks.run_check import Found, run_check
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch

CHECK = "the candidate touches only the files it may touch"


def check_touched_files(
    approved: WhatItMayTouch, touched: set[str] | frozenset[str] | tuple[str, ...]
) -> Result:
    """Whether every file the candidate touches is a file path on `approved`.

    The caller gives `touched`: every path the candidate adds, changes, or deletes, and both the
    old and the new path of a rename, each relative to the member's root. This check doesn't work
    that out. A path given twice is compared once.

    A path that `approved` wouldn't take as a file path is couldn't check; a path it would take
    but doesn't hold is failed, and failed outranks couldn't check. No path is couldn't check,
    since it can't be told from a read that found nothing. `approved` or `touched` of the wrong
    type is the caller's mistake, and is refused with `ValueError`.
    """
    if type(approved) is not WhatItMayTouch:
        raise ValueError("what is approved isn't what it may touch")
    if type(touched) not in (set, frozenset, tuple) or any(type(p) is not str for p in touched):
        raise ValueError("the touched paths aren't a set or tuple of texts")
    paths = frozenset(touched)
    return run_check(CHECK, lambda: _compare(approved, paths))


def _compare(approved: WhatItMayTouch, paths: frozenset[str]) -> Found:
    approved_files = sum(1 for kind, _ in approved.items if kind is ItemKind.FILE_PATH)
    things = f"touched paths, against {approved_files} approved file paths"
    if not paths:
        return Found(0, things, unchecked=("the candidate touches no file",))
    off_list = refused = 0
    for path in paths:
        try:
            covered = approved.covers(ItemKind.FILE_PATH, path)
        except ValueError:
            # Not swallowed: a path the list would refuse can't be compared, so it's counted and
            # answered couldn't check. Its message isn't kept, as the answer gives only counts.
            refused += 1
            continue
        if not covered:
            off_list += 1
    problems = (f"touched paths that aren't on what it may touch: {off_list}",) if off_list else ()
    unchecked = (
        (f"touched paths that what it may touch refuses to compare: {refused}",) if refused else ()
    )
    return Found(len(paths), things, problems, unchecked)
