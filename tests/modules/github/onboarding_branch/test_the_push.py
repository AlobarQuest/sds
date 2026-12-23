"""The onboarding branch's push: made, already there, refused, or couldn't check."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_answers import BranchWrite, Why
from sds.modules.github.branch_writer import onboarding_branch
from tests.modules.github.conftest import OTHER_COMMIT
from tests.modules.github.onboarding_branch.conftest import (
    BRANCH,
    COMMIT,
    READ_REF,
    REFS,
    created,
    exists,
)


def test_the_branch_is_made_at_the_commit(brancher, github):
    github.on(REFS, created())
    answer = brancher.push(COMMIT)
    assert (answer.answer, answer.commit) == (BranchWrite.DONE, COMMIT)


def test_a_branch_at_another_commit_is_taken(brancher, github, made):
    github.on(REFS, exists())
    github.on(READ_REF, made.ref(OTHER_COMMIT, BRANCH))
    answer = brancher.push(COMMIT)
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.TAKEN)


def test_a_refusal_with_no_branch_there_is_githubs(brancher, github):
    github.on(REFS, Reply(403, b'{"message": "made up"}'))
    answer = brancher.push(COMMIT)
    assert (answer.answer, answer.why) == (BranchWrite.REFUSED, Why.GITHUB)


@pytest.mark.parametrize("reply", [created(OTHER_COMMIT), Reply(500, b""), Reply(201, b"{}")])
def test_an_unknown_outcome_with_no_branch_there_is_couldnt_check(brancher, github, reply):
    github.on(REFS, reply)
    assert brancher.push(COMMIT).answer is BranchWrite.COULDNT_CHECK


def test_a_branch_that_cant_be_read_after_no_answer_is_couldnt_check(brancher, github):
    github.raises = OSError("zz-text")
    answer = brancher.push(COMMIT)
    assert answer.answer is BranchWrite.COULDNT_CHECK
    assert "zz-text" not in answer.reason


def test_the_branch_is_named_by_the_repository_and_the_commit(repository):
    assert onboarding_branch(repository, COMMIT) == BRANCH
    assert onboarding_branch(repository, OTHER_COMMIT) != BRANCH
