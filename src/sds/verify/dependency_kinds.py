"""The check declared for each of SDS's kinds of change (D-122).

Each kind's check compares the major numbers of the approved version's dependency: its old and its
new version, as the client approved them. It reads the approved version only, never the candidate,
so nothing Make made picks or tunes it (rule 34). Whether the candidate moves the dependency as
approved is `dependency_move`'s. A version of either kind with no dependency is couldn't check.
"""

from collections.abc import Callable
from typing import Final

from sds.checks.run_check import CouldntCheckError, Found
from sds.make.candidate import Candidate
from sds.members_and_directives.kinds_of_change import (
    KINDS_OF_CHANGE,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.propose.proposal_version import ProposalVersion
from sds.verify.kind_check import ItsCheck, KindCheck, KindChecks
from sds.verify.major_version import to_a_new_major_version, within_its_major_version

NO_DEPENDENCY: Final = "the approved version names no dependency to compare"


def _of_the_approved_pair(comparison: Callable[[str, str], Found]) -> ItsCheck:
    def check(version: ProposalVersion, candidate: Candidate) -> Found:
        if version.dependency is None:
            raise CouldntCheckError(NO_DEPENDENCY)
        return comparison(version.dependency.old, version.dependency.new)

    return check


KIND_CHECKS: Final = KindChecks(
    KINDS_OF_CHANGE,
    [
        KindCheck(WITHIN_ITS_MAJOR_VERSION, _of_the_approved_pair(within_its_major_version)),
        KindCheck(TO_A_NEW_MAJOR_VERSION, _of_the_approved_pair(to_a_new_major_version)),
    ],
)
