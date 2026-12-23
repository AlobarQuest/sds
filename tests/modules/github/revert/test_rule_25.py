"""Rule 25, the revert writer's part: it writes only the rollback its work names, and says what it
will write before it does.

Its permit names each exact request, by method, path, and body: the repository's read, both
commits' reads, the reads of the default branch and of the rollback's own, the read of the commit
that branch holds, one commit create of the tree before the merge on the merged commit, and one
`updateRefs` that makes the rollback's branch at the revert, only while there's no such branch,
never forced. It never allows a PATCH, a blob, a tree, a write to the default branch or any other,
another `beforeOid`, or another repository.
"""

import json

import pytest

from sds.checks.json_text import compact_text
from sds.modules.github.repository import API_HOST, Repository
from sds.modules.github.revert_answers import Revert
from sds.modules.github.revert_writer import (
    GitHubRevertWriter,
    Rollback,
    asked_to_revert,
    new_branch,
    new_commit,
    permit_for_revert,
)
from sds.modules.github.update_refs import FoundRepository, id_read


@pytest.fixture
def found(a_revert):
    return FoundRepository(a_revert.REPOSITORY_ID, "main")


@pytest.fixture
def whole_permit(repository, a_revert, found):
    """The permit once every read is done and the revert commit is made."""
    return permit_for_revert(
        repository,
        a_revert.ROLLBACK,
        found=found,
        head=a_revert.THEIRS,
        tree=a_revert.TREE,
        revert=a_revert.REVERT,
    )


def with_update(body, **changed):
    """`body`, an `updateRefs`, with its ref update's `changed` fields, as the writer writes."""
    whole = json.loads(body)
    whole["variables"]["input"]["refUpdates"][0] |= changed
    return compact_text(whole).encode()


def with_commit(body, **changed):
    """`body`, a commit create, with its `changed` fields, as the writer writes."""
    return compact_text(json.loads(body) | changed).encode()


def test_rule_25_the_revert_writer_has_one_rollback_and_no_other_method():
    public = {name for name in dir(GitHubRevertWriter) if not name.startswith("_")}
    assert public == {"roll_back"}


def test_rule_25_the_answer_names_the_repository_branch_and_commits_before_it_writes(
    roll_back, github, a_revert
):
    a_revert.ready(github)
    answer = roll_back()
    assert answer.answer is Revert.DONE
    for named in ("example-owner/example-app", a_revert.BRANCH, a_revert.MERGED, a_revert.BEFORE):
        assert named in answer.asked
    assert "one commit" in answer.asked


def test_rule_25_an_answer_before_the_read_names_the_repository_and_commits(
    roll_back, github, a_revert, repository
):
    answer = roll_back()
    assert answer.answer is Revert.COULDNT_CHECK
    assert answer.asked == asked_to_revert(repository, a_revert.ROLLBACK)
    for named in ("example-owner/example-app", a_revert.MERGED, a_revert.BEFORE):
        assert named in answer.asked


def test_rule_25_the_permit_names_each_exact_request(repository, a_revert, found, whole_permit):
    commits = f"{a_revert.REPO}/git/commits"
    rollback = a_revert.ROLLBACK
    allowed = [
        ("POST", "/graphql", id_read(repository)),
        ("GET", f"{commits}/{a_revert.MERGED}", None),
        ("GET", f"{commits}/{a_revert.BEFORE}", None),
        ("GET", a_revert.READ_REF, None),
        ("GET", a_revert.READ_BRANCH, None),
        ("GET", f"{commits}/{a_revert.THEIRS}", None),
        ("POST", commits, new_commit(rollback, a_revert.TREE)),
        ("POST", "/graphql", new_branch(found, rollback, a_revert.REVERT)),
    ]
    assert all(whole_permit.allows(*request) is True for request in allowed)
    assert len(whole_permit.requests) == len(allowed)


def test_rule_25_each_write_is_allowed_only_once_what_it_needs_is_read(repository, a_revert, found):
    rollback = a_revert.ROLLBACK
    create = ("POST", a_revert.COMMITS, new_commit(rollback, a_revert.TREE))
    update = ("POST", "/graphql", new_branch(found, rollback, a_revert.REVERT))
    before_any_read = permit_for_revert(repository, rollback)
    before_the_commit = permit_for_revert(repository, rollback, found=found, tree=a_revert.TREE)
    assert before_any_read.allows(*create) is False
    assert before_any_read.allows("GET", a_revert.READ_REF, None) is False
    assert before_the_commit.allows(*create) is True
    assert before_the_commit.allows(*update) is False


@pytest.mark.parametrize(
    "changed",
    [
        {"force": True},
        {"name": "refs/heads/main"},
        {"name": "refs/heads/release"},
        {"name": "refs/tags/main"},
        {"beforeOid": "6" * 40},
        {"afterOid": "6" * 40},
        {"afterOid": "0" * 40},
    ],
    ids=[
        "force",
        "the default branch",
        "another branch",
        "a tag",
        "another beforeOid",
        "another commit",
        "a delete",
    ],
)
def test_rule_25_the_permit_refuses_any_other_update(a_revert, found, whole_permit, changed):
    update = new_branch(found, a_revert.ROLLBACK, a_revert.REVERT)
    assert whole_permit.allows("POST", "/graphql", with_update(update, **changed)) is False


def test_rule_25_the_permit_refuses_another_repositorys_id(a_revert, whole_permit):
    other = FoundRepository("R_another-node-id", "main")
    update = new_branch(other, a_revert.ROLLBACK, a_revert.REVERT)
    assert whole_permit.allows("POST", "/graphql", update) is False


@pytest.mark.parametrize(
    "changed",
    [
        {"tree": "d" * 40},
        {"parents": ["6" * 40]},
        {"parents": ["4" * 40, "5" * 40]},
        {"message": "another message"},
    ],
    ids=["another tree", "another parent", "two parents", "another message"],
)
def test_rule_25_the_permit_refuses_any_other_commit(a_revert, whole_permit, changed):
    create = new_commit(a_revert.ROLLBACK, a_revert.TREE)
    assert whole_permit.allows("POST", a_revert.COMMITS, with_commit(create, **changed)) is False


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PATCH", "/repos/example-owner/example-app/git/refs/heads/main"),
        ("POST", "/repos/example-owner/example-app/git/refs"),
        ("POST", "/repos/example-owner/example-app/git/blobs"),
        ("POST", "/repos/example-owner/example-app/git/trees"),
        ("DELETE", "/repos/example-owner/example-app/git/refs/heads/main"),
        ("GET", "/repos/example-owner/example-app/git/ref/heads/release"),
        ("GET", "/repos/example-owner/other-app/git/ref/heads/main"),
        ("POST", "/repos/example-owner/other-app/git/commits"),
        ("POST", "/repos/example-owner/example-app/pulls"),
        ("POST", "/graphql/other"),
    ],
)
def test_rule_25_the_permit_refuses_every_other_request(whole_permit, method, path):
    assert whole_permit(method, API_HOST, path) is False


def test_rule_25_the_permit_refuses_another_host(whole_permit):
    assert whole_permit("POST", "example.com", "/graphql") is False


def test_rule_25_the_permit_is_for_its_repository_only(a_revert, found):
    other = permit_for_revert(
        Repository("example-owner", "other-app"),
        a_revert.ROLLBACK,
        found=found,
        tree=a_revert.TREE,
    )
    assert other.allows("POST", a_revert.COMMITS, new_commit(a_revert.ROLLBACK, a_revert.TREE)) is (
        False
    )


@pytest.mark.parametrize("revert", ["0" * 40, "4" * 40, "5" * 40])
def test_rule_25_the_branch_is_never_made_at_no_or_a_named_commit(a_revert, found, revert):
    with pytest.raises(ValueError):
        new_branch(found, a_revert.ROLLBACK, revert)


@pytest.mark.parametrize(
    ("merged", "before"),
    [
        ("4" * 39, "5" * 40),
        ("4" * 40, "5" * 41),
        ("A" * 40, "5" * 40),
        ("main", "5" * 40),
        (None, "5" * 40),
        ("4" * 40, "4" * 40),
    ],
    ids=["a short id", "a long id", "uppercase", "a branch", "none", "one commit twice"],
)
def test_rule_25_anything_but_two_full_commits_is_refused_before_any_call(
    writer, github, a_revert, merged, before
):
    a_revert.ready(github)
    with pytest.raises(ValueError):
        writer.roll_back(Rollback(a_revert.WORK, merged, before, a_revert.BRANCH))
    assert github.sent == []


@pytest.mark.parametrize("work", ["", "   ", None, 7], ids=["empty", "blank", "none", "a number"])
def test_rule_25_a_rollback_names_its_work(writer, github, a_revert, work):
    with pytest.raises(ValueError):
        writer.roll_back(Rollback(work, a_revert.MERGED, a_revert.BEFORE, a_revert.BRANCH))
    assert github.sent == []


@pytest.mark.parametrize("branch", ["main", "", None, "sds/c/revert-1", "sds/revert-1"])
def test_rule_25_a_rollback_names_a_branch_of_sdss_own(a_revert, branch):
    with pytest.raises(ValueError):
        Rollback(a_revert.WORK, a_revert.MERGED, a_revert.BEFORE, branch)


def test_rule_25_the_default_branch_is_never_the_one_written(a_revert):
    found = FoundRepository(a_revert.REPOSITORY_ID, a_revert.BRANCH)
    with pytest.raises(ValueError):
        new_branch(found, a_revert.ROLLBACK, a_revert.REVERT)
