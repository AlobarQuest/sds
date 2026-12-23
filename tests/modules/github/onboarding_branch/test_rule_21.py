"""Rule 21, onboarding's branch: its wait ends at a time limit, and a second run does no harm."""

import pytest

from sds.checks.result import Answer
from sds.modules.github.branch_answers import BranchWrite
from sds.modules.github.pushed_checks import TIME_LIMIT
from tests.modules.github.onboarding_branch.conftest import (
    BRANCH,
    COMMIT,
    READ_REF,
    REFS,
    TESTS,
    exists,
    on_runs,
    on_suites,
    suite,
    suites,
    updates,
)


def test_rule_21_a_wait_for_the_checks_ends_at_its_time_limit(
    pushed_checks, pushes, github, around
):
    on_suites(github, suites())
    assert pushed_checks.ran(COMMIT, (TESTS,)).answer is Answer.FAILED
    assert around.now == TIME_LIMIT
    assert len(updates(github)) == 1


def test_rule_21_a_second_run_finds_the_first_ones_branch_and_deletes_it(
    pushed_checks, pushes, github, made
):
    github.on(REFS, exists())
    github.on(READ_REF, made.ref(COMMIT, BRANCH))
    on_suites(github, suites(suite()))
    on_runs(github, made.check_runs(made.run()))
    assert pushed_checks.ran(COMMIT, (TESTS,)).answer is Answer.PASSED
    assert len(updates(github)) == 1


@pytest.mark.parametrize("failure", [OSError("zz"), TimeoutError()])
def test_rule_21_the_push_is_sent_once_whatever_becomes_of_it(brancher, github, failure):
    github.raises = failure
    assert brancher.push(COMMIT).answer is BranchWrite.COULDNT_CHECK
    assert [sent.path for sent in github.sent if sent.method == "POST"] == [REFS]
