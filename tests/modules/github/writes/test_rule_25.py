"""Rule 25, the GitHub writer's part: it writes one ref of its one repository, and nothing else.

Its permit names each exact method and path the write uses, for that repository's default branch.
Anything else is refused, and a refused request sends nothing.
"""

import pytest

from sds.identity_and_secrets.outbound import Refused
from sds.modules.github.repository import API_HOST
from sds.modules.github.writer import GitHubWriter, permit_for_write


def test_rule_25_the_writer_has_one_write_and_no_other_method():
    public = {name for name in dir(GitHubWriter) if not name.startswith("_")}
    assert public == {"put_on_default_branch"}


def test_rule_25_the_permit_names_each_exact_method_and_path(repository, write):
    permit = permit_for_write(repository, write.BRANCH)
    assert permit("GET", API_HOST, write.REPO) is True
    assert permit("GET", API_HOST, write.READ_REF) is True
    assert permit("PATCH", API_HOST, write.WRITE_REF) is True


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PATCH", "/repos/example-owner/other-app/git/refs/heads/main"),
        ("PATCH", "/repos/other-owner/example-app/git/refs/heads/main"),
        ("PATCH", "/repos/example-owner/example-app/git/refs/heads/other"),
        ("PATCH", "/repos/example-owner/example-app/git/refs/heads/main/x"),
        ("PATCH", "/repos/example-owner/example-app/git/refs/tags/main"),
        ("PATCH", "/repos/example-owner/example-app"),
        ("POST", "/repos/example-owner/example-app/git/refs"),
        ("PUT", "/repos/example-owner/example-app/pulls/7/merge"),
        ("DELETE", "/repos/example-owner/example-app/git/refs/heads/main"),
        ("PUT", "/repos/example-owner/example-app/git/refs/heads/main"),
        ("POST", "/repos/example-owner/example-app/git/refs/heads/main"),
        ("GET", "/repos/example-owner/example-app/git/refs/heads/main"),
        ("GET", "/repos/example-owner/example-app/pulls/7"),
        ("GET", "/repos/example-owner/other-app/git/ref/heads/main"),
        ("PATCH", "/repos/example-owner/example-app/git/ref/heads/main"),
    ],
)
def test_rule_25_a_request_the_permit_doesnt_name_is_refused_and_sends_nothing(
    outbound, github, repository, token, made, write, method, path
):
    with pytest.raises(Refused):
        outbound.send(
            method,
            API_HOST,
            path,
            query=(),
            headers={"User-Agent": "a test"},
            permit=permit_for_write(repository, write.BRANCH),
            credential=token,
            body=b"{}",
            timeout=made.TIMEOUT,
        )
    assert github.sent == []


def test_rule_25_the_permit_refuses_another_host(repository, write):
    permit = permit_for_write(repository, write.BRANCH)
    assert permit("PATCH", "elsewhere.example", write.WRITE_REF) is False


def test_rule_25_the_write_goes_only_to_its_repositorys_default_branch(writer, github, write):
    write.on_default_branch(github, "trunk")
    github.on(f"{write.REPO}/git/ref/heads/trunk", write.ref(write.VERIFIED, branch="trunk"))
    write.on_ancestry(github, write.CANDIDATE, write.VERIFIED, is_ancestor=False)
    write.on_ancestry(github, write.VERIFIED, write.CANDIDATE, is_ancestor=True)
    github.on(f"{write.REPO}/git/refs/heads/trunk", write.ref(write.CANDIDATE, branch="trunk"))
    writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED)
    [sent] = write.writes(github)
    assert (sent.method, sent.path) == ("PATCH", f"{write.REPO}/git/refs/heads/trunk")
    for method, path in write.methods(github):
        assert path == write.REPO or path.startswith(f"{write.REPO}/")


@pytest.mark.parametrize("commit", ["../refs", "B" * 40, "b" * 39, "b" * 41, "main", ""])
def test_rule_25_a_commit_of_the_wrong_shape_sends_nothing(writer, github, write, commit):
    with pytest.raises(ValueError):
        writer.put_on_default_branch(commit, write.VERIFIED)
    with pytest.raises(ValueError):
        writer.put_on_default_branch(write.CANDIDATE, commit)
    assert github.sent == []


def test_rule_25_a_writer_takes_one_repository_and_its_token_as_a_secrets_value(
    repository, outbound, made
):
    with pytest.raises(ValueError):
        GitHubWriter(repository, made.TOKEN, outbound, timeout=made.TIMEOUT)
    with pytest.raises(ValueError):
        GitHubWriter("example-owner/example-app", made.TOKEN, outbound, timeout=made.TIMEOUT)
