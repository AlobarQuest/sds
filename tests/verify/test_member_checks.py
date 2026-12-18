"""Verify's check on the member's own required checks: the read's three answers as a check's."""

import pytest

from sds.checks.result import Answer
from sds.modules.github.member_checks_call import MemberChecks
from sds.verify.member_checks import CHECK, check_member_checks, couldnt_check


def test_passed_is_passed_counting_the_required_checks():
    result = check_member_checks(MemberChecks(Answer.PASSED, ("lint", "tests")))
    assert (result.check, result.answer, result.examined) == (
        CHECK,
        Answer.PASSED,
        "2 required checks",
    )


def test_failed_is_failed_naming_the_checks_that_failed():
    result = check_member_checks(MemberChecks(Answer.FAILED, ("lint", "tests"), ("tests",)))
    assert result.answer is Answer.FAILED
    assert result.reason == "required checks that failed: tests"


def test_couldnt_check_is_couldnt_check_with_the_reads_reason():
    result = check_member_checks(MemberChecks(Answer.COULDNT_CHECK, reason="still running"))
    assert (result.answer, result.reason) == (Answer.COULDNT_CHECK, "still running")
    assert couldnt_check("not the module's").answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize("given", [None, Answer.PASSED, "passed"])
def test_anything_but_the_read_is_refused(given):
    with pytest.raises(ValueError):
        check_member_checks(given)


def test_couldnt_check_says_githubs_status_where_the_read_holds_one():
    read = MemberChecks(Answer.COULDNT_CHECK, reason="the read failed", status=403)
    result = check_member_checks(read)
    assert result.reason == "the read failed: GitHub answered 403"
