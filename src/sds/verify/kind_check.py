"""Verify's check that a candidate is of its proposal version's kind of change (D-118).

Each declared kind of change may have its own check, which code declares. The check that runs is
picked from the version's kind alone, before the candidate is read, so nothing Make made picks,
skips, or tunes it (rule 34). Work the client asked for has no kind, so no kind check applies to
it. No reason this module writes repeats the version's kind: it came from the record (rules 23
and 30). A declared check's own reasons are its code's, and it holds to the same.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import NoReturn

from sds.checks.result import Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.make.candidate import Candidate
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.propose.proposal_version import ProposalVersion

CHECK = "the candidate is of its kind of change"

type ItsCheck = Callable[[ProposalVersion, Candidate], Found]


@dataclass(frozen=True)
class KindCheck:
    """A declared kind of change and its own check, which reports what it found."""

    kind: KindOfChange
    check: ItsCheck

    def __post_init__(self) -> None:
        if type(self.kind) is not KindOfChange:
            raise ValueError("a kind check is for a kind of change")
        if not callable(self.check):
            raise ValueError("a kind check needs a check to run")

    @property
    def name(self) -> str:
        return self.kind.name


class KindChecks:
    """The declared kinds of change, and the checks declared for them: at most one for each."""

    def __init__(self, kinds: Declared[KindOfChange], checks: Iterable[KindCheck]) -> None:
        if type(kinds) is not Declared:
            raise ValueError("the kinds of change aren't a declared list")
        self._kinds = tuple(kinds)
        checks = tuple(checks)
        if any(type(each) is not KindCheck for each in checks):
            raise ValueError("a declared kind check isn't a kind check")
        self._checks = Declared("kind check", checks)
        for each in self._checks:
            if each.kind not in self._kinds:
                raise ValueError("a kind check's kind isn't a declared kind of change")

    def picked(self, kind: str) -> ItsCheck:
        """The check for `kind`, matched exactly. The reasons never repeat `kind`."""
        if not any(each.name == kind for each in self._kinds):
            raise CouldntCheckError("the version's kind isn't a declared kind of change")
        for each in self._checks:
            if each.name == kind:
                return each.check
        raise CouldntCheckError("the version's kind of change has no declared check")


class NoKindCheck(Enum):
    """No kind check applies: the work has no kind. It's not a result, so it's never passed."""

    ASKED_FOR = "no kind check applies: the client asked for this work"

    def __bool__(self) -> NoReturn:
        raise TypeError("no kind check applies; compare this with `is`")


def check_kind(
    version: ProposalVersion, candidate: Candidate, checks: KindChecks
) -> Result | NoKindCheck:
    """The version's kind's own check, run on the candidate.

    A version with no kind, which is work the client asked for, gives `NoKindCheck.ASKED_FOR` and
    runs nothing. A kind that isn't declared, or has no check, is couldn't check. Arguments of the
    wrong type are the caller's mistake, and are refused with `ValueError`.
    """
    if type(version) is not ProposalVersion:
        raise ValueError("what was approved isn't a proposal version")
    if type(candidate) is not Candidate:
        raise ValueError("what Make made isn't a candidate")
    if type(checks) is not KindChecks:
        raise ValueError("the checks aren't the declared kind checks")
    if version.kind is None:
        return NoKindCheck.ASKED_FOR
    kind = version.kind

    def run() -> Found:
        its_check = checks.picked(kind)
        return its_check(version, candidate)

    return run_check(CHECK, run)
