"""Whether the required checks run on a branch SDS pushes: only that branch's runs count, a run
still going is couldn't check, and none by the time limit is failed."""

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.pushed_checks import STILL_GOING, TIME_LIMIT, Ran
from tests.modules.github.onboarding_branch.conftest import (
    BRANCH,
    COMMIT,
    REFS,
    TESTS,
    on_runs,
    on_suites,
    suite,
    suites,
    updates,
)

pytestmark = pytest.mark.usefixtures("pushes")


def test_a_required_check_that_ran_on_the_branch_passes_without_waiting(
    pushed_checks, github, made, around
):
    on_suites(github, suites(suite()))
    on_runs(github, made.check_runs(made.run()))
    assert pushed_checks.ran(COMMIT, (TESTS,)) == Ran(Answer.PASSED)
    assert around.now == 0


def test_a_check_that_ran_and_failed_still_ran(pushed_checks, github, made):
    on_suites(github, suites(suite()))
    on_runs(github, made.check_runs(made.run(conclusion="failure")))
    assert pushed_checks.ran(COMMIT, (TESTS,)).answer is Answer.PASSED


def test_the_default_branchs_runs_at_the_commit_dont_count(pushed_checks, github, made, around):
    on_suites(github, suites(suite(branch="main"), suite(2, branch=None)))
    on_runs(github, made.check_runs(made.run()))
    assert pushed_checks.ran(COMMIT, (TESTS,)) == Ran(Answer.FAILED)
    assert around.now == TIME_LIMIT


def test_a_check_that_starts_late_is_waited_for(pushed_checks, github, made, around):
    on_suites(github, suites(), suites(suite(status="queued")), suites(suite()))
    going = made.run(status="in_progress", conclusion=None)
    on_runs(github, made.check_runs(), made.check_runs(going), made.check_runs(made.run()))
    assert pushed_checks.ran(COMMIT, (TESTS,)).answer is Answer.PASSED
    assert 0 < around.now < TIME_LIMIT


def test_a_required_check_that_didnt_run_is_named(pushed_checks, github, made):
    on_suites(github, suites(suite()))
    on_runs(github, made.check_runs(made.run()))
    required = (TESTS, RequiredCheck("lint", None))
    assert pushed_checks.ran(COMMIT, required) == Ran(Answer.FAILED, ("lint",))


@pytest.mark.parametrize("conclusion", ["skipped", "neutral"])
def test_a_required_check_that_only_skipped_didnt_run(pushed_checks, github, made, conclusion):
    on_suites(github, suites(suite()))
    on_runs(github, made.check_runs(made.run(conclusion=conclusion)))
    assert pushed_checks.ran(COMMIT, (TESTS,)) == Ran(Answer.FAILED, ("tests",))


def test_a_check_run_by_another_app_than_the_rules_didnt_run(pushed_checks, github, made):
    on_suites(github, suites(suite()))
    on_runs(github, made.check_runs(made.run(app=99)))
    required = (RequiredCheck("tests", made.APP_ID),)
    assert pushed_checks.ran(COMMIT, required).answer is Answer.FAILED


def test_a_run_still_going_at_the_limit_is_couldnt_check(pushed_checks, github, made):
    on_suites(github, suites(suite(status="in_progress")))
    on_runs(github, made.check_runs(made.run(status="in_progress", conclusion=None)))
    assert pushed_checks.ran(COMMIT, (TESTS,)) == Ran(Answer.COULDNT_CHECK, reason=STILL_GOING)


def test_a_missing_check_is_couldnt_check_while_another_is_still_going(pushed_checks, github, made):
    """A job that waits for another has no run until that one ends."""
    on_suites(github, suites(suite(status="in_progress")))
    going = made.run(name="lint", status="in_progress", conclusion=None)
    on_runs(github, made.check_runs(going))
    assert pushed_checks.ran(COMMIT, (TESTS,)).answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize(
    ("slug", "answer"),
    [("github-actions", Answer.COULDNT_CHECK), ("made-up", Answer.FAILED), (None, Answer.FAILED)],
)
def test_only_actions_own_suite_with_no_run_yet_is_still_going(
    pushed_checks, github, made, slug, answer
):
    """GitHub makes a queued suite for another app that may never run anything."""
    on_suites(github, suites(suite(status="queued", slug=slug)))
    on_runs(github, made.check_runs())
    assert pushed_checks.ran(COMMIT, (TESTS,)).answer is answer


def test_a_last_read_that_didnt_work_is_couldnt_check(pushed_checks, github):
    on_suites(github, Reply(403, b"{}"))
    found = pushed_checks.ran(COMMIT, (TESTS,))
    assert found == Ran(Answer.COULDNT_CHECK, reason="GitHub answered 403")


def test_a_suite_at_another_commit_is_couldnt_check(pushed_checks, github, made):
    on_suites(github, suites(suite(commit=made.OTHER_COMMIT)))
    assert pushed_checks.ran(COMMIT, (TESTS,)).answer is Answer.COULDNT_CHECK


def test_a_refused_push_is_couldnt_check_and_deletes_nothing(pushed_checks, github):
    github.on(REFS, Reply(403, b"{}"))
    found = pushed_checks.ran(COMMIT, (TESTS,))
    assert found.answer is Answer.COULDNT_CHECK
    assert "couldn't push a branch" in found.reason
    assert updates(github) == []


def test_a_delete_that_couldnt_be_checked_says_which_branch(pushed_checks, github, made, around):
    github.on("/graphql", Reply(500, b""))
    on_suites(github, suites(suite()))
    on_runs(github, made.check_runs(made.run()))
    assert pushed_checks.ran(COMMIT, (TESTS,)).answer is Answer.PASSED
    assert "couldn't check" in around.said[-1] and BRANCH in around.said[-1]


def test_whether_the_checks_ran_cant_be_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(Ran(Answer.PASSED))
