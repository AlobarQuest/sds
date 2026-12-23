"""The fake GitHub's protected default branch takes no commit its required checks haven't passed on,
by any of the ways GitHub gives, and with a pull request required, only a pull request's merge."""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from tests.fakes.github.access.conftest import the_apps_own
from tests.fakes.github.conftest import HOST, GitHub, Repository


class Asked:
    """A repository with a commit on its default branch, a later one on `work`, and its asks."""

    def __init__(self, **rule):
        self.repository = Repository("made-up", "a-web", **rule)
        self.head = self.repository.commit_files({"a.txt": ("100644", b"one\n")})
        tree = self.repository.commits[self.head]["tree"]
        self.later = self.repository.commit(tree, [self.head], "a later commit")
        self.repository.branches |= {"main": self.head, "work": self.later}
        self.github = GitHub(self.repository)
        self.github.tokens["made-up"] = the_apps_own(self.repository)

    def ask(self, method, path, body) -> Reply:
        """The reply, which a known repository always gets."""
        headers = {"Authorization": "Bearer made-up"}
        sent = json.dumps(body).encode()
        reply = self.github(method, f"https://{HOST}/{path}", headers, sent, 5)
        assert reply is not None
        return reply

    def patches(self):
        path = "repos/made-up/a-web/git/refs/heads/main"
        return self.ask("PATCH", path, {"sha": self.later, "force": False})

    def updates_refs(self):
        move = {"name": "refs/heads/main", "beforeOid": self.head, "afterOid": self.later}
        given = {"repositoryId": self.repository.node_id, "refUpdates": [move]}
        return self.ask("POST", "graphql", {"variables": {"input": given}})

    def merges(self):
        pull = {"title": "made up", "body": "", "head": "work", "base": "main"}
        number = json.loads(self.ask("POST", "repos/made-up/a-web/pulls", pull).body)["number"]
        path = f"repos/made-up/a-web/pulls/{number}/merge"
        return self.ask("PUT", path, {"sha": self.later, "merge_method": "merge"})

    @property
    def moved(self):
        return self.repository.branches["main"] != self.head


@pytest.mark.parametrize("conclusion", ["failure", None], ids=["failed", "not finished"])
@pytest.mark.parametrize("way", [Asked.patches, Asked.updates_refs, Asked.merges])
def test_a_commit_its_checks_havent_passed_on_is_refused_by_every_way(way, conclusion):
    asked = Asked(by_pull_request=False)
    asked.repository.conclusions[asked.later] = conclusion
    way(asked)
    assert not asked.moved


@pytest.mark.parametrize("way", [Asked.patches, Asked.updates_refs, Asked.merges])
def test_a_commit_with_no_check_is_refused_by_every_way(way):
    asked = Asked(by_pull_request=False)
    way(asked)
    assert not asked.moved


@pytest.mark.parametrize("way", [Asked.patches, Asked.updates_refs, Asked.merges])
def test_a_checked_commit_is_taken(way):
    asked = Asked(by_pull_request=False)
    asked.repository.conclusions[asked.later] = "success"
    way(asked)
    assert asked.moved


@pytest.mark.parametrize("way", [Asked.patches, Asked.updates_refs])
def test_with_a_pull_request_required_only_its_merge_moves_the_branch(way):
    asked = Asked()
    asked.repository.conclusions[asked.later] = "success"
    way(asked)
    assert not asked.moved
    asked.merges()
    assert asked.moved
