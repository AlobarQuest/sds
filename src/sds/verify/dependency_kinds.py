"""The check declared for each of SDS's kinds of change on a dependency (D-122). A rotation's check
is its secret store module's check step, in `sds.verify.rotation`.

Each update's check compares the major numbers of the approved version's dependency: its old and
its new version, as they were approved. House rule 7's patch checks that the approved new version
is later than the old one and outside the vulnerable range of the advisory the approved version
holds. Each reads the approved version only, never the candidate, so nothing Make made picks or
tunes it (rule 34). Whether the candidate moves the dependency to exactly the approved version is
`dependency_move`'s, so a candidate still in the range fails one or the other. A version with no
dependency, or a patch with no advisory, is couldn't check.
"""

from collections.abc import Callable
from typing import Final

from sds.checks.run_check import CouldntCheckError, Found
from sds.make.candidate import Candidate
from sds.members_and_directives.kinds_of_change import (
    KINDS_OF_CHANGE,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.propose.proposal_version import ProposalVersion
from sds.verify.kind_check import ItsCheck, KindCheck, KindChecks
from sds.verify.major_version import is_later, to_a_new_major_version, within_its_major_version
from sds.verify.vulnerable_range import read_range

NO_DEPENDENCY: Final = "the approved version names no dependency to compare"
NO_ADVISORY: Final = "the approved patch names no advisory to check against"


def _of_the_approved_pair(comparison: Callable[[str, str], Found]) -> ItsCheck:
    def check(version: ProposalVersion, candidate: Candidate) -> Found:
        if version.dependency is None:
            raise CouldntCheckError(NO_DEPENDENCY)
        return comparison(version.dependency.old, version.dependency.new)

    return check


def _outside_the_advisory(version: ProposalVersion, candidate: Candidate) -> Found:
    """One problem each when the approved new version isn't later than the old one, or the
    advisory's range still holds it."""
    if version.dependency is None:
        raise CouldntCheckError(NO_DEPENDENCY)
    if version.advisory is None:
        raise CouldntCheckError(NO_ADVISORY)
    old, new = version.dependency.old, version.dependency.new
    problems = []
    if not is_later(old, new):
        problems.append("the approved new version isn't later than the old one")
    if read_range(version.advisory.vulnerable).holds(new):
        problems.append("the advisory's vulnerable range still holds the approved new version")
    return Found(1, "patched dependency version", tuple(problems))


KIND_CHECKS: Final = KindChecks(
    KINDS_OF_CHANGE,
    [
        KindCheck(WITHIN_ITS_MAJOR_VERSION, _of_the_approved_pair(within_its_major_version)),
        KindCheck(TO_A_NEW_MAJOR_VERSION, _of_the_approved_pair(to_a_new_major_version)),
        KindCheck(SECURITY_PATCH, _outside_the_advisory),
    ],
)
