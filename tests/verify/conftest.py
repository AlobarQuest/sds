"""Made-up kinds of change, their checks, a version of each, and candidates, for Verify's tests."""

from dataclasses import dataclass, field, replace

from sds.checks.result import Result
from sds.checks.run_check import Found
from sds.make.candidate import Candidate
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.verify.kind_check import NoKindCheck

# Distinctive, so a test can show it never appears in a result.
MARKER = "zz-kind-marker-q9"

FIRST = KindOfChange("made-up first change")
SECOND = KindOfChange("made-up second change")
UNCHECKED = KindOfChange("made-up change with no check")
MARKED = KindOfChange(MARKER)
KINDS = Declared("kind of change", [FIRST, SECOND, UNCHECKED, MARKED])

ASKED_FOR = ProposalVersion(
    restatement="update the menu",
    what_would_change="the menu shows prices",
    may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, "app/menu.py"),)),
    client="client-1",
    member="member-1",
    what_the_client_sees="prices on the menu",
)

# Three candidates that differ in commit, base, and statement.
CANDIDATES = (
    Candidate(commit="a" * 40, base="b" * 40),
    Candidate(commit="c" * 40, base="d" * 40, statement=((ItemKind.SETTING, "PAGE_SIZE"),)),
    Candidate(statement=((ItemKind.DATABASE, SECOND.name),)),
)


def of_kind(kind: str | None) -> ProposalVersion:
    return replace(ASKED_FOR, kind=kind)


def result_of(outcome: Result | NoKindCheck) -> Result:
    assert isinstance(outcome, Result)
    return outcome


@dataclass
class Recording:
    """A kind's check that keeps each candidate it's given, and reports what it's told to."""

    found: Found = field(default_factory=lambda: Found(1, "made-up things"))
    seen: list[Candidate] = field(default_factory=list)

    def __call__(self, version: ProposalVersion, candidate: Candidate) -> Found:
        self.seen.append(candidate)
        return self.found
