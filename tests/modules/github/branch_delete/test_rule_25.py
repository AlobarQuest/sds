"""Rule 25, the branch deleter's part: it deletes only the round's branch its caller names, and
says what it will delete before it does.

Its permit names each exact request, by method, path, and body: the repository's read, then one
`updateRefs` for the branch at SDS's commit, once that read has given the repository's id and
default branch, and the branch's read. It never allows a REST DELETE, `force`, a ref outside
`refs/heads/sds/`, or the default branch.
"""

import json

import pytest

from sds.checks.json_text import compact_text
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import (
    GitHubBranchDeleter,
    asked_to_delete,
    permit_for_delete,
    update_refs,
)
from sds.modules.github.repository import API_HOST
from sds.modules.github.update_refs import FoundRepository, id_read


@pytest.fixture
def found(a_delete):
    return FoundRepository(a_delete.REPOSITORY_ID, "main")


def with_update(body, **changed):
    """`body`, an `updateRefs`, with its ref update's `changed` fields, as the deleter writes."""
    whole = json.loads(body)
    whole["variables"]["input"]["refUpdates"][0] |= changed
    return compact_text(whole).encode()


def test_rule_25_the_branch_deleter_has_one_delete_and_no_other_method():
    public = {name for name in dir(GitHubBranchDeleter) if not name.startswith("_")}
    assert public == {"delete_branch"}


def test_rule_25_the_answer_names_the_branch_and_commit_even_when_nothing_was_deleted(
    deleter, github, a_delete
):
    answer = deleter.delete_branch(a_delete.BRANCH, a_delete.COMMIT)
    assert answer.answer is BranchDelete.COULDNT_CHECK
    assert answer.asked == asked_to_delete(a_delete.BRANCH, a_delete.COMMIT)
    assert a_delete.BRANCH in answer.asked
    assert a_delete.COMMIT in answer.asked


def test_rule_25_the_permit_names_each_exact_request(repository, a_delete, found):
    permit = permit_for_delete(repository, a_delete.BRANCH, a_delete.COMMIT, found=found)
    update = update_refs(a_delete.REPOSITORY_ID, a_delete.BRANCH, a_delete.COMMIT)
    assert permit.allows("POST", "/graphql", id_read(repository)) is True
    assert permit.allows("POST", "/graphql", update) is True
    assert permit.allows("GET", a_delete.READ_REF, None) is True
    assert permit("POST", API_HOST, "/graphql") is True
    assert permit("GET", API_HOST, a_delete.READ_REF) is True


def test_rule_25_update_refs_is_allowed_only_once_the_repository_is_read(repository, a_delete):
    permit = permit_for_delete(repository, a_delete.BRANCH, a_delete.COMMIT)
    update = update_refs(a_delete.REPOSITORY_ID, a_delete.BRANCH, a_delete.COMMIT)
    assert permit.allows("POST", "/graphql", update) is False


def test_rule_25_the_permit_refuses_a_rest_delete(repository, a_delete, found):
    permit = permit_for_delete(repository, a_delete.BRANCH, a_delete.COMMIT, found=found)
    assert permit("DELETE", API_HOST, a_delete.REST_DELETE) is False
    assert permit.allows("DELETE", a_delete.REST_DELETE, None) is False
    assert permit("PATCH", API_HOST, a_delete.REST_DELETE) is False


@pytest.mark.parametrize(
    "changed",
    [
        {"force": True},
        {"name": "refs/heads/main"},
        {"name": "refs/tags/sds/x"},
        {"beforeOid": "6" * 40},
        {"afterOid": "6" * 40},
    ],
    ids=["force", "another branch", "a tag", "another commit", "a move, not a delete"],
)
def test_rule_25_the_permit_refuses_any_other_update(repository, a_delete, found, changed):
    permit = permit_for_delete(repository, a_delete.BRANCH, a_delete.COMMIT, found=found)
    update = update_refs(a_delete.REPOSITORY_ID, a_delete.BRANCH, a_delete.COMMIT)
    assert permit.allows("POST", "/graphql", with_update(update, **changed)) is False


def test_rule_25_the_permit_refuses_another_repositorys_id(repository, a_delete, found):
    permit = permit_for_delete(repository, a_delete.BRANCH, a_delete.COMMIT, found=found)
    other = update_refs("R_another-node-id", a_delete.BRANCH, a_delete.COMMIT)
    assert permit.allows("POST", "/graphql", other) is False


def test_rule_25_the_permit_refuses_the_default_branch(repository, a_delete):
    found = FoundRepository(a_delete.REPOSITORY_ID, a_delete.BRANCH)
    permit = permit_for_delete(repository, a_delete.BRANCH, a_delete.COMMIT, found=found)
    update = update_refs(a_delete.REPOSITORY_ID, a_delete.BRANCH, a_delete.COMMIT)
    assert permit.allows("POST", "/graphql", update) is False


@pytest.mark.parametrize("branch", ["main", "feature/sds", "sds/x/round-1", "refs/heads/sds/x"])
def test_rule_25_a_branch_outside_the_rounds_is_refused(repository, a_delete, branch):
    with pytest.raises(ValueError):
        permit_for_delete(repository, branch, a_delete.COMMIT)
    with pytest.raises(ValueError):
        update_refs(a_delete.REPOSITORY_ID, branch, a_delete.COMMIT)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/repos/example-owner/example-app/git/refs"),
        ("GET", "/repos/example-owner/example-app/git/ref/heads/main"),
        ("GET", "/repos/example-owner/other-app/git/ref/heads/sds/x/round-1"),
        ("POST", "/graphql/other"),
    ],
)
def test_rule_25_the_permit_refuses_every_other_request(repository, a_delete, found, method, path):
    permit = permit_for_delete(repository, a_delete.BRANCH, a_delete.COMMIT, found=found)
    assert permit(method, API_HOST, path) is False


def test_rule_25_the_permit_refuses_another_host(repository, a_delete, found):
    permit = permit_for_delete(repository, a_delete.BRANCH, a_delete.COMMIT, found=found)
    assert permit("POST", "example.com", "/graphql") is False
