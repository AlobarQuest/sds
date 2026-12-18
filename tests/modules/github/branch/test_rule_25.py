"""Rule 25, the branch writer's part: it makes one commit and one new branch in its one repository.

Its permit names each exact method and path the write uses, built from the base and the branch,
and a commit's read only for the head its branch read returned. The reference request names its
branch in the body, so a test reads the body sent. It never sends a PATCH or a DELETE, or `force`.
"""

import json

import pytest

from sds.identity_and_secrets.outbound import Refused
from sds.modules.github.branch_writer import GitHubBranchWriter, permit_for_branch, round_branch
from sds.modules.github.repository import API_HOST
from tests.modules.github.branch.conftest import WORK

REPO = "/repos/example-owner/example-app"


def test_rule_25_the_branch_writer_has_one_write_and_no_other_method():
    public = {name for name in dir(GitHubBranchWriter) if not name.startswith("_")}
    assert public == {"write_round"}


def test_rule_25_the_permit_names_each_exact_method_and_path(repository, a_round):
    permit = permit_for_branch(repository, a_round.BASE, a_round.BRANCH)
    for method, path in [
        ("GET", a_round.READ_BASE),
        ("POST", a_round.BLOBS),
        ("POST", a_round.TREES),
        ("POST", a_round.COMMITS),
        ("POST", a_round.REFS),
        ("GET", a_round.READ_REF),
    ]:
        assert permit(method, API_HOST, path) is True


def test_rule_25_a_heads_read_is_allowed_only_for_the_head_named(repository, a_round):
    head = f"{a_round.GIT}/commits/{a_round.THEIRS}"
    assert (
        permit_for_branch(repository, a_round.BASE, a_round.BRANCH)("GET", API_HOST, head) is False
    )
    permit = permit_for_branch(repository, a_round.BASE, a_round.BRANCH, head=a_round.THEIRS)
    assert permit("GET", API_HOST, head) is True
    assert permit("GET", API_HOST, f"{a_round.GIT}/commits/{a_round.ELSEWHERE}") is False


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PATCH", f"{REPO}/git/refs/heads/main"),
        ("PATCH", f"{REPO}/git/refs/heads/sds/x/round-1"),
        ("DELETE", f"{REPO}/git/refs/heads/main"),
        ("DELETE", f"{REPO}/git/refs"),
        ("PUT", f"{REPO}/git/refs"),
        ("POST", "/repos/example-owner/other-app/git/refs"),
        ("POST", "/repos/other-owner/example-app/git/blobs"),
        ("GET", "/repos/example-owner/other-app/git/commits/" + "a" * 40),
        ("GET", f"{REPO}/git/commits/" + "6" * 40),
        ("GET", f"{REPO}/git/ref/heads/main"),
        ("GET", f"{REPO}/git/refs/heads/" + round_branch(WORK, 1)),
        ("GET", f"{REPO}/commits/" + "a" * 40),
        ("POST", f"{REPO}/git/refs/heads/main"),
        ("POST", f"{REPO}/git/tags"),
        ("POST", f"{REPO}/pulls"),
        ("GET", REPO),
    ],
)
def test_rule_25_a_request_the_permit_doesnt_name_is_refused_and_sends_nothing(
    outbound, github, repository, token, made, a_round, method, path
):
    with pytest.raises(Refused):
        outbound.send(
            method,
            API_HOST,
            path,
            query=(),
            headers={"User-Agent": "a test"},
            permit=permit_for_branch(repository, a_round.BASE, a_round.BRANCH),
            credential=token,
            body=b"{}",
            timeout=made.TIMEOUT,
        )
    assert github.sent == []


def test_rule_25_the_permit_refuses_another_host(repository, a_round):
    permit = permit_for_branch(repository, a_round.BASE, a_round.BRANCH)
    assert permit("POST", "elsewhere.example", a_round.REFS) is False


def test_rule_25_the_reference_body_names_the_rounds_branch_and_nothing_else(
    write_round, github, a_round
):
    a_round.ready(github)
    write_round()
    [sent] = a_round.ref_requests(github)
    body = json.loads(sent.body)
    assert body == {
        "ref": "refs/heads/" + round_branch(a_round.WORK, a_round.ROUND),
        "sha": a_round.COMMIT,
    }


@pytest.mark.parametrize("refused", [True, False], ids=["the branch taken", "done"])
def test_rule_25_the_write_sends_no_patch_no_delete_and_no_force(
    write_round, github, a_round, refused
):
    a_round.ready(github, ref=a_round.refused(422) if refused else None)
    if refused:
        a_round.on_head(github, a_round.THEIRS, a_round.OTHER_TREE, a_round.BASE)
    write_round()
    assert {method for method, _ in a_round.methods(github)} <= {"GET", "POST"}
    for sent in github.sent:
        assert b"force" not in (sent.body or b"")
        assert sent.path.startswith(f"{a_round.GIT}/")


@pytest.mark.parametrize("repository", ["example-owner/example-app", None])
def test_rule_25_a_branch_writer_is_built_only_for_one_repository(
    token, outbound, made, repository
):
    with pytest.raises(ValueError):
        GitHubBranchWriter(repository, token, outbound, timeout=made.TIMEOUT)
