"""Run one check. A check reports what it found, and the answer is worked out here.

A check's code never says "passed". An error, a wrong return, or nothing examined can't become one.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sds.checks.result import Answer, Result


class CouldntCheckError(Exception):
    """Raised inside a check that can't get its answer. The message is the reason."""


@dataclass(frozen=True)
class Found:
    """What a check found.

    `count` is how many things it examined, and `things` names them. `problems` are what is wrong.
    `unchecked` is what it meant to examine and couldn't. `notes` are lines printed after the
    answer, whatever it is.
    """

    count: int
    things: str
    problems: tuple[str, ...] = ()
    unchecked: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


def run_check(name: str, check: Callable[[], Found]) -> Result:
    try:
        found = check()
        return _answer(name, found)
    except CouldntCheckError as error:
        return Result(name, Answer.COULDNT_CHECK, str(error).strip() or "the check gave no reason")
    except (Exception, SystemExit) as error:
        # SystemExit too: code inside a check that exits with 0 must not end the run as a success.
        return Result(name, Answer.COULDNT_CHECK, f"{type(error).__name__}: {error}")


def _answer(name: str, found: Found) -> Result:
    if not isinstance(found, Found):
        raise CouldntCheckError(f"the check returned {found!r}, which isn't what a check returns")
    examined = f"{found.count} {found.things}"
    reason = "; ".join(found.problems + found.unchecked)
    if found.problems:
        return Result(name, Answer.FAILED, reason, examined, found.notes)
    if found.unchecked:
        return Result(name, Answer.COULDNT_CHECK, reason, examined, found.notes)
    if found.count <= 0:
        reason = f"examined no {found.things}"
        return Result(name, Answer.COULDNT_CHECK, reason, examined, found.notes)
    return Result(name, Answer.PASSED, examined=examined, notes=found.notes)
