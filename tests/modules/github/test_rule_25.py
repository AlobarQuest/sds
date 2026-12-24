"""Rule 25, the GitHub reader's part: it reads its one repository, by GET, and nothing else.

The reads take no repository, so another one can't be named through them; the permit holds the
line below them, after dot segments are resolved, and a refused request sends nothing.
"""

import pytest

from sds.identity_and_secrets.outbound import Refused
from sds.modules.github.reader import LOCK_FILE, GitHubReader
from sds.modules.github.repository import API_HOST, Repository, permit_for

READS = {
    "check_run",
    "is_ancestor",
    "runs_on_branch",
    "files_changed",
    "lines_changed",
    "file_modes",
    "locked_version",
    "locked_versions",
    "installed",
    "manifest_text",
    "pull_request",
    "workflow_runs",
    "required_checks",
    "default_branch",
    "default_branch_head",
    "branch_rule",
    "protection",
    "file_at",
    "pull_requests",
    "tree",
}


def test_rule_25_the_reader_has_its_reads_and_no_other_method():
    public = {name for name in dir(GitHubReader) if not name.startswith("_")}
    assert public == READS


def test_rule_25_every_request_is_a_get_with_no_body_on_the_one_repository(reader, github, made):
    made.on_check_runs(github, made.COMMIT, made.check_runs())
    made.on_workflow_runs(github, made.COMMIT, made.workflow_runs())
    made.on_commit(github, made.COMMIT)
    reader.check_run(made.COMMIT, "tests", page_limit=2)
    reader.is_ancestor(made.COMMIT, made.OTHER_COMMIT)
    reader.files_changed(made.COMMIT, made.OTHER_COMMIT)
    reader.lines_changed(made.COMMIT, made.OTHER_COMMIT)
    made.on_modes(github, made.THIRD_COMMIT, made.OTHER_COMMIT, made.entry("app.py"))
    reader.file_modes(made.THIRD_COMMIT, ["app.py"])
    reader.pull_request(7)
    reader.workflow_runs(made.COMMIT, page_limit=2)
    reader.required_checks("main")
    reader.branch_rule("main")
    reader.protection("main")
    reader.file_at(made.COMMIT, "Dockerfile")
    reader.pull_requests("sds/round", "main")
    reader.tree(made.COMMIT)
    reader.runs_on_branch(made.COMMIT, "sds/round", page_limit=2)
    assert len(github.sent) >= 5
    for sent in github.sent:
        assert sent.method == "GET"
        assert sent.body is None
        assert sent.url.startswith(f"https://{API_HOST}{made.REPO}/")


def test_rule_25_the_head_read_gets_the_one_repository_and_then_only_under_it(reader, github, made):
    github.on(made.REPO, made.repository("main"))
    github.on(f"{made.REPO}/git/ref/heads/main", made.ref(made.COMMIT))
    reader.default_branch_head()
    [repository, ref] = github.sent
    for sent in github.sent:
        assert sent.method == "GET"
        assert sent.body is None
    assert repository.url == f"https://{API_HOST}{made.REPO}"
    assert ref.url.startswith(f"https://{API_HOST}{made.REPO}/")


def test_rule_25_the_locked_version_read_sends_one_get_to_the_one_repository(reader, github, made):
    lock = made.lock({"node_modules/left-pad": {"version": "1.3.0"}})
    made.on_lock(github, made.COMMIT, made.contents(lock))
    assert reader.locked_version(made.COMMIT, "left-pad").value == "1.3.0"
    [sent] = github.sent
    assert sent.method == "GET"
    assert sent.body is None
    assert sent.path == f"{made.REPO}/contents/{LOCK_FILE}"
    assert sent.query == {"ref": made.COMMIT}


@pytest.mark.parametrize("name", ["a/node_modules/b", "../other-app", "@scope/a/b", "x\n"])
def test_rule_25_a_dependency_name_that_could_name_another_entry_sends_nothing(
    reader, github, made, name
):
    with pytest.raises(ValueError):
        reader.locked_version(made.COMMIT, name)
    assert github.sent == []


@pytest.mark.parametrize(
    "path",
    [
        "/repos/other-owner/example-app/pulls/7",
        "/repos/example-owner/other-app/pulls/7",
        "/repos/example-owner/example-app-2/pulls/7",
        "/repos/example-owner/example-app/../other-app/pulls/7",
        "/repos/example-owner/example-app/./../../other-owner/example-app/pulls/7",
        "/repos/example-owner/example-app/%2e%2e/other-app/pulls/7",
        "/repos/example-owner/example-app/x%2F..%2F..%2Fother-app/pulls/7",
        "/repos/example-owner/example-app/pulls/7\n",
        "/user",
    ],
)
def test_rule_25_a_request_outside_the_repository_is_refused_and_sends_nothing(
    outbound, github, repository, token, made, path
):
    with pytest.raises(Refused):
        outbound.send(
            "GET",
            API_HOST,
            path,
            query=(),
            headers={"User-Agent": "a test"},
            permit=permit_for(repository),
            credential=token,
            body=None,
            timeout=made.TIMEOUT,
        )
    assert github.sent == []


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_rule_25_the_permit_refuses_every_method_but_get(
    outbound, github, repository, token, made, method
):
    with pytest.raises(Refused):
        outbound.send(
            method,
            API_HOST,
            f"{made.REPO}/pulls/7",
            query=(),
            headers={"User-Agent": "a test"},
            permit=permit_for(repository),
            credential=token,
            body=None,
            timeout=made.TIMEOUT,
        )
    assert github.sent == []


def test_rule_25_the_permit_refuses_another_host(repository, made):
    permit = permit_for(repository)
    assert permit("GET", API_HOST, f"{made.REPO}/pulls/7") is True
    assert permit("GET", "elsewhere.example", f"{made.REPO}/pulls/7") is False


@pytest.mark.parametrize(
    "branch", ["../../other-app", "main/../../x", ".hidden", "a..b", "a b", "", "main\n", "-x"]
)
def test_rule_25_a_branch_that_could_leave_the_repository_sends_nothing(reader, github, branch):
    with pytest.raises(ValueError):
        reader.required_checks(branch)
    assert github.sent == []


@pytest.mark.parametrize("path", ["../other-app/contents/x", "a/b", "..", ".git", "x\n"])
def test_rule_25_a_file_that_isnt_at_the_root_sends_nothing(reader, github, made, path):
    with pytest.raises(ValueError):
        reader.file_at(made.COMMIT, path)
    assert github.sent == []


@pytest.mark.parametrize("commit", ["../pulls", "A" * 40, "a" * 39, "a" * 41, "main", ""])
def test_rule_25_a_commit_of_the_wrong_shape_sends_nothing(reader, github, made, commit):
    with pytest.raises(ValueError):
        reader.check_run(commit, "tests", page_limit=1)
    with pytest.raises(ValueError):
        reader.workflow_runs(commit, page_limit=1)
    with pytest.raises(ValueError):
        reader.is_ancestor(commit, made.COMMIT)
    with pytest.raises(ValueError):
        reader.is_ancestor(made.COMMIT, commit)
    assert github.sent == []


@pytest.mark.parametrize(
    ("owner", "name"),
    [
        ("..", "example-app"),
        ("example-owner", ".."),
        ("example-owner", "."),
        ("own/er", "example-app"),
        ("example-owner", "app/../x"),
        ("-owner", "example-app"),
        ("example-owner", ""),
        ("", "example-app"),
        ("o" * 40, "example-app"),
    ],
)
def test_rule_25_a_repository_of_the_wrong_shape_is_refused(owner, name):
    with pytest.raises(ValueError):
        Repository(owner, name)
