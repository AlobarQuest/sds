"""Verify's check that the member's own required checks pass on the candidate's exact commit
(rule 10: nothing which worked before is broken).

It reads the GitHub module's member's checks read (`member_checks_call`) and gives its three
answers as a check's. Its count is the required checks the read names. A failed reason names the
checks that failed, which the member's settings name, and never one of GitHub's words; a couldn't
check reason is the read's own, in fixed words, with GitHub's HTTP status where the read holds one,
such as "GitHub answered 403".
"""

from typing import Final

from sds.checks.result import Answer, Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.modules.github.answers import with_status
from sds.modules.github.member_checks_call import MemberChecks

CHECK: Final = "the member's required checks pass on the candidate's commit"
THINGS: Final = "required checks"


def check_member_checks(read: MemberChecks) -> Result:
    """The check's result on the member's checks read."""
    if type(read) is not MemberChecks:
        raise ValueError("the member's checks check reads the member's checks read")
    return run_check(CHECK, lambda: _found(read))


def couldnt_check(reason: str) -> Result:
    """The check's couldn't check, for a read the stage couldn't take, with `reason`."""
    return check_member_checks(MemberChecks(Answer.COULDNT_CHECK, reason=reason))


def _found(read: MemberChecks) -> Found:
    if read.answer is Answer.COULDNT_CHECK:
        raise CouldntCheckError(with_status(read.reason, read.status))
    problems = (f"required checks that failed: {', '.join(read.failed)}",) if read.failed else ()
    return Found(len(read.required), THINGS, problems)
