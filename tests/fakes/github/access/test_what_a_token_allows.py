"""The fake GitHub refuses a request that its token's permissions or its repository don't allow, so
a token asked for with too little fails the tests that use it."""

import json

import pytest

from sds.landlord.github_app import PERMISSIONS, READ_PERMISSIONS
from tests.fakes.github.access.conftest import Access, needed_for
from tests.fakes.github.conftest import HOST, GitHub, Repository, _Answers

NO_COMMIT = "0" * 40


@pytest.fixture
def github():
    made = [Repository("made-up", name) for name in ("a-web", "b-web")]
    for each in made:
        each.branches["main"] = each.commit_files({"a.txt": ("100644", b"one\n")})
    return GitHub(*made)


def ask(github, method, path, body=None, token=None):
    headers = {"Authorization": f"Bearer {token}"}
    sent = None if body is None else json.dumps(body).encode()
    reply = github(method, f"https://{HOST}/{path}", headers, sent, 5)
    return reply.status, json.loads(reply.body or b"null")


def issued(github, permissions, name="a-web"):
    asked = {"repositories": [name], "permissions": permissions}
    return ask(github, "POST", "app/installations/1/access_tokens", asked)


def token(github, permissions):
    status, body = issued(github, permissions)
    assert status == 201
    return body["token"]


def update_refs(github, name="a-web"):
    repository = github.repositories[f"made-up/{name}"]
    head = repository.branches["main"]
    made = {"name": "refs/heads/work", "beforeOid": NO_COMMIT, "afterOid": head}
    given = {"repositoryId": repository.node_id, "refUpdates": [made]}
    return {"variables": {"input": given}}


def test_a_token_that_reads_code_reads_it_and_changes_nothing(github):
    reads = token(github, READ_PERMISSIONS)
    repository = github.repositories["made-up/a-web"]
    head = repository.branches["main"]
    assert ask(github, "GET", f"repos/made-up/a-web/git/trees/{head}", token=reads)[0] == 200
    new = {"ref": "refs/heads/work", "sha": head}
    assert ask(github, "POST", "repos/made-up/a-web/git/refs", new, reads)[0] == 403
    pull = {"title": "x", "head": "main", "base": "main"}
    assert ask(github, "POST", "repos/made-up/a-web/pulls", pull, reads)[0] == 403
    _, body = ask(github, "POST", "graphql", update_refs(github), reads)
    assert body["errors"][0]["type"] == "FORBIDDEN"
    assert (set(repository.branches), repository.pulls) == ({"main"}, {})


@pytest.mark.parametrize("missing", ["checks", "administration"])
def test_a_read_its_token_lacks_the_permission_for_is_refused(github, missing):
    head = github.repositories["made-up/a-web"].branches["main"]
    path = {
        "checks": f"commits/{head}/check-runs?check_name=tests",
        "administration": "branches/main/protection/required_status_checks",
    }[missing]
    less = {name: level for name, level in PERMISSIONS.items() if name != missing}
    assert ask(github, "GET", f"repos/made-up/a-web/{path}", token=token(github, less))[0] == 403
    whole = token(github, PERMISSIONS)
    assert ask(github, "GET", f"repos/made-up/a-web/{path}", token=whole)[0] == 200


def test_a_repository_its_token_isnt_for_is_as_one_that_isnt_there(github):
    whole = token(github, PERMISSIONS)
    assert ask(github, "GET", "repos/made-up/a-web", token=whole)[0] == 200
    assert ask(github, "GET", "repos/made-up/b-web", token=whole)[0] == 404
    _, body = ask(github, "POST", "graphql", update_refs(github, "b-web"), whole)
    assert body["errors"][0]["type"] == "NOT_FOUND"
    assert set(github.repositories["made-up/b-web"].branches) == {"main"}


def test_a_token_it_didnt_issue_is_refused(github):
    assert ask(github, "GET", "repos/made-up/a-web", token="made-up")[0] == 401
    assert ask(github, "POST", "graphql", update_refs(github), "made-up")[0] == 401


@pytest.mark.parametrize("more", [{"issues": "write"}, {"administration": "write"}])
def test_a_token_with_more_than_the_app_has_isnt_issued(github, more):
    assert issued(github, PERMISSIONS | more)[0] == 422
    assert github.tokens == {}


def test_every_request_the_fake_answers_has_its_permission_stated():
    routes = _Answers(Repository("made-up", "a-web"), {})._routes()
    parts = {"pulls/": "pulls/1/merge"}
    stated = {
        (method, path): needed_for(method, parts.get(path, path) if method == "PUT" else path)
        for method, path in routes
    }
    assert [route for route, needed in stated.items() if needed is None] == []


def test_write_holds_read_and_read_doesnt_hold_write():
    writes, reads = (Access(frozenset(), {"contents": level}) for level in ("write", "read"))
    assert writes.allows(("contents", "read")) and not reads.allows(("contents", "write"))
