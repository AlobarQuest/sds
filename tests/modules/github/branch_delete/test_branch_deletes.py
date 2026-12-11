"""A round's branch delete: its four answers, and the two GraphQL requests it sends."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_delete_answers import BranchDelete, DeleteAnswer
from sds.modules.github.branch_deleter import DEFAULT_BRANCH, asked_to_delete


def test_a_branch_at_sds_commit_is_deleted(deleter, github, a_delete):
    a_delete.ready(github)
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    asked = asked_to_delete(a_delete.BRANCH, a_delete.COMMIT)
    assert answer == DeleteAnswer(asked, BranchDelete.DELETED)


def test_the_delete_sends_the_id_read_then_one_update_refs(deleter, github, a_delete):
    a_delete.ready(github)
    deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert a_delete.methods(github) == [("POST", "/graphql"), ("POST", "/graphql")]
    read, update = a_delete.graphql(github)
    assert read["variables"] == {"owner": "example-owner", "name": "example-app"}
    assert "repository(owner: $owner, name: $name)" in read["query"]
    assert update["variables"] == {
        "input": {
            "repositoryId": a_delete.REPOSITORY_ID,
            "refUpdates": [
                {
                    "name": f"refs/heads/{a_delete.BRANCH}",
                    "beforeOid": a_delete.COMMIT,
                    "afterOid": a_delete.ZEROS,
                    "force": False,
                }
            ],
        }
    }
    assert "updateRefs(input: $input)" in update["query"]


def test_a_refused_precondition_leaves_the_branch_with_the_head_read(deleter, github, a_delete):
    a_delete.ready(github, a_delete.errors("UNPROCESSABLE"))
    a_delete.on_head(github, a_delete.THEIRS)
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert (answer.answer, answer.head) == (BranchDelete.LEFT, a_delete.THEIRS)
    assert a_delete.methods(github)[-1] == ("GET", a_delete.READ_REF)


def test_a_branch_github_says_isnt_there_is_already_gone(deleter, github, a_delete):
    a_delete.ready(github, a_delete.errors("NOT_FOUND"))
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.ALREADY_GONE
    assert a_delete.methods(github)[-1] == ("GET", a_delete.READ_REF)


@pytest.mark.parametrize(
    "refusal",
    [
        Reply(200, b'{"data": {"updateRefs": null}, "errors": [{"type": "FORBIDDEN"}]}'),
        Reply(200, b'{"data": null, "errors": [{"type": "NOT_FOUND"}, {"type": "FORBIDDEN"}]}'),
        Reply(200, b'{"errors": [{"message": "no type"}]}'),
        Reply(403, b'{"message": "Resource not accessible by integration"}'),
        Reply(401, b'{"message": "Bad credentials"}'),
    ],
    ids=["forbidden", "not found and forbidden", "no type", "a 403", "a 401"],
)
def test_githubs_own_refusal_with_no_branch_is_couldnt_check(deleter, github, a_delete, refusal):
    a_delete.ready(github, refusal)
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert "for its own reason" in answer.reason


def test_githubs_own_refusal_with_sds_commit_still_there_is_couldnt_check(
    deleter, github, a_delete
):
    a_delete.ready(github, a_delete.errors("FORBIDDEN"))
    a_delete.on_head(github, a_delete.COMMIT)
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert "still holds SDS's commit" in answer.reason


def test_githubs_own_refusal_never_gives_githubs_text(deleter, github, a_delete):
    a_delete.ready(github, a_delete.errors("FORBIDDEN", message="zz-githubs-own-words"))
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert "zz-githubs-own-words" not in repr(answer)


def test_the_default_branch_is_never_deleted(deleter, github, a_delete):
    a_delete.ready(github, repository=a_delete.repository(default_branch=a_delete.BRANCH))
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert (answer.answer, answer.reason) == (BranchDelete.COULDNT_CHECK, DEFAULT_BRANCH)
    assert a_delete.updates(github) == []


def test_a_repository_with_no_default_branch_still_deletes(deleter, github, a_delete):
    a_delete.ready(github, repository=a_delete.repository(default_branch=None))
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.DELETED


def test_an_id_read_that_fails_sends_no_update(deleter, github, a_delete):
    github.on(a_delete.GRAPHQL, Reply(500, b"{}"))
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert a_delete.updates(github) == []


@pytest.mark.parametrize(
    ("branch", "commit"),
    [
        ("main", "3" * 40),
        ("sds/not-a-fingerprint/round-1", "3" * 40),
        ("sds/" + "a" * 20 + "/round-0", "3" * 40),
        ("sds/" + "a" * 20 + "/round-1/more", "3" * 40),
        ("refs/heads/sds/" + "a" * 20 + "/round-1", "3" * 40),
        (None, "3" * 40),
        ("sds/" + "a" * 20 + "/round-1", "main"),
        ("sds/" + "a" * 20 + "/round-1", "3" * 39),
        ("sds/" + "a" * 20 + "/round-1", "0" * 40),
    ],
)
def test_a_branch_or_commit_of_another_shape_is_refused_and_sends_nothing(
    deleter, github, branch, commit
):
    with pytest.raises(ValueError):
        deleter.delete_branch(branch, commit)
    assert github.sent == []
