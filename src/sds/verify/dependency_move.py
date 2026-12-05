"""Verify's two checks that a dependency update's candidate moves its dependency as approved.

The base holds the approved old version (D-124), and the commit holds the approved new version
(D-123), each read from npm's lock file by the GitHub module's locked version read, which the stage
asks for in a call named `LOCKED_VERSIONS`. What each compares with is the approved version's
dependency, never the candidate's, so Make can't change it (rule 34). A version's text must equal
the approved one exactly: the lock file is outside SDS (rule 30), and an exact match to a checked
value is the check. The commit check also fails when the approved new version isn't later than the
old one by SemVer's precedence, so an unchanged or lowered version fails.

A read that couldn't check is that check's couldn't check. When the read can't be asked for, both
checks are couldn't check, with one fixed reason. No reason here repeats a name or a version text
(rules 23 and 30).
"""

from dataclasses import dataclass
from typing import Final

from sds.checks.result import Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.make.candidate import Candidate
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import a_dependency_name
from sds.propose.dependency import Dependency
from sds.verify.major_version import is_later

LOCKED_VERSIONS: Final = "the dependency's locked versions"
BASE_HOLDS_OLD: Final = "the base holds the approved old version"
COMMIT_HOLDS_NEW: Final = "the commit holds the approved new version"
_EXAMINED: Final = "locked version"


@dataclass(frozen=True)
class LockedRead:
    """What the locked version read asks for: the approved dependency's name, at the candidate's
    base and at its commit."""

    name: str
    base: str
    commit: str


def to_read(dependency: Dependency, candidate: Candidate) -> LockedRead | tuple[Result, Result]:
    """The locked version read to ask for, or both checks' couldn't check when it can't be asked
    for: the approved name isn't in npm's form, or the candidate has no base and commit."""
    try:
        a_dependency_name(dependency.name)
    except ValueError:
        # Not swallowed: an approved name that isn't npm's form is couldn't check on both checks,
        # with this fixed reason, and no call is made.
        return couldnt_check("the approved dependency's name isn't in npm's form")
    if candidate.base is None or candidate.commit is None:
        return couldnt_check("the candidate has no base and commit to read the lock file at")
    return LockedRead(dependency.name, candidate.base, candidate.commit)


def couldnt_check(reason: str) -> tuple[Result, Result]:
    """Both checks, couldn't check, for `reason`, which is fixed words."""

    def unread() -> Found:
        raise CouldntCheckError(reason)

    return run_check(BASE_HOLDS_OLD, unread), run_check(COMMIT_HOLDS_NEW, unread)


def checked(
    dependency: Dependency, at_base: GitHubAnswer[str], at_commit: GitHubAnswer[str]
) -> tuple[Result, Result]:
    """Both checks, on the base's read and the commit's read of the dependency's locked version."""
    return (
        run_check(BASE_HOLDS_OLD, lambda: _base_holds_old(dependency, at_base)),
        run_check(COMMIT_HOLDS_NEW, lambda: _commit_holds_new(dependency, at_commit)),
    )


def _base_holds_old(dependency: Dependency, at_base: GitHubAnswer[str]) -> Found:
    return Found(1, _EXAMINED, _held(at_base, dependency.old, "base", "old"))


def _commit_holds_new(dependency: Dependency, at_commit: GitHubAnswer[str]) -> Found:
    problems = _held(at_commit, dependency.new, "commit", "new")
    if not is_later(dependency.old, dependency.new):
        problems += ("the approved new version isn't later than the approved old one",)
    return Found(1, _EXAMINED, problems)


def _held(read: GitHubAnswer[str], approved: str, side: str, which: str) -> tuple[str, ...]:
    """What's wrong with one side's read, against the approved version. A read that couldn't
    check raises, with the read's own fixed reason."""
    if read.answer is Read.COULDNT_CHECK:
        raise CouldntCheckError(read.reason)
    if read.answer is Read.NOT_THERE:
        return (f"the dependency isn't locked at the {side}",)
    if read.value != approved:
        return (f"the {side}'s locked version isn't the approved {which} version",)
    return ()
