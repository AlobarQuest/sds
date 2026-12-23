"""Rule 35, onboarding's branch: while the Warden's stop isn't clear, nothing is pushed, and a
branch already pushed is left, and said to be."""

from sds.checks.result import Answer
from sds.modules.github.pushed_checks import STOPPED, Ran
from tests.modules.github.onboarding_branch.conftest import (
    BRANCH,
    COMMIT,
    TESTS,
    on_suites,
    suites,
    updates,
)


def test_rule_35_nothing_is_pushed_while_the_stop_isnt_clear(pushed_checks, pushes, github, around):
    around.clear = [False]
    assert pushed_checks.ran(COMMIT, (TESTS,)) == Ran(Answer.COULDNT_CHECK, reason=STOPPED)
    assert github.sent == []


def test_rule_35_nothing_is_pushed_once_the_stop_is_set_during_the_first_read(
    pushed_checks, pushes, github, around
):
    around.clear = [True, False]
    on_suites(github, suites())
    assert pushed_checks.ran(COMMIT, (TESTS,)) == Ran(Answer.COULDNT_CHECK, reason=STOPPED)
    assert {sent.method for sent in github.sent} == {"GET"}


def test_rule_35_a_stop_during_the_wait_leaves_the_branch_and_says_so(
    pushed_checks, pushes, github, around
):
    around.clear = [True, True, False]
    on_suites(github, suites())
    pushed_checks.ran(COMMIT, (TESTS,))
    assert updates(github) == []
    assert "stop" in around.said[-1] and BRANCH in around.said[-1]
