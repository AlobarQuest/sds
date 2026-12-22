"""A branch deleter over the read half's fake GitHub, and the replies a round's delete meets.

Nothing here is real. GitHub's GraphQL endpoint takes both of the delete's requests at one path,
so `ready` answers them in turn: the repository's read, then `updateRefs`.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.github.branch_deleter import GitHubBranchDeleter
from sds.modules.github.branch_writer import round_branch
from tests.modules.github.branch.conftest import WORK

BRANCH = round_branch(WORK, 1)
COMMIT = "3" * 40
THEIRS = "6" * 40
REPOSITORY_ID = "R_made-up-node-id"
ZEROS = "0" * 40


class Delete:
    """Paths, inputs, and GitHub's bodies for a round's delete in `example-owner/example-app`."""

    REPO = "/repos/example-owner/example-app"
    GRAPHQL = "/graphql"
    BRANCH = BRANCH
    COMMIT = COMMIT
    THEIRS = THEIRS
    REPOSITORY_ID = REPOSITORY_ID
    ZEROS = ZEROS
    READ_REF = f"{REPO}/git/ref/heads/{BRANCH}"
    REST_DELETE = f"{REPO}/git/refs/heads/{BRANCH}"

    @staticmethod
    def repository(node_id=REPOSITORY_ID, default_branch="main"):
        ref = None if default_branch is None else {"name": default_branch}
        return {"data": {"repository": {"id": node_id, "defaultBranchRef": ref}}}

    DELETED = {"data": {"updateRefs": {"clientMutationId": None}}}

    @staticmethod
    def errors(*types, message="made-up refusal"):
        """GitHub's GraphQL refusal: one error for each type, `None` for an error with no type."""
        listed = [{"message": message} | ({} if kind is None else {"type": kind}) for kind in types]
        return {"data": {"updateRefs": None}, "errors": listed}

    @staticmethod
    def ref(commit, branch=BRANCH):
        return {
            "ref": f"refs/heads/{branch}",
            "node_id": "made-up-node",
            "url": "https://api.github.com/made-up",
            "object": {"type": "commit", "sha": commit, "url": "https://api.github.com/made-up"},
        }

    @classmethod
    def ready(cls, github, update=None, *, repository=None):
        """GitHub before a delete: its repository's read, then `updateRefs` answered by `update`."""
        first = cls.repository() if repository is None else repository
        github.on(cls.GRAPHQL, first, cls.DELETED if update is None else update)

    @classmethod
    def on_head(cls, github, head):
        github.on(cls.READ_REF, cls.ref(head))

    @staticmethod
    def graphql(github):
        """The JSON body of each request sent to GitHub's GraphQL endpoint, in turn."""
        return [json.loads(sent.body) for sent in github.sent if sent.path == "/graphql"]

    @classmethod
    def updates(cls, github):
        return [body for body in cls.graphql(github) if "updateRefs" in body["query"]]

    @staticmethod
    def methods(github):
        return [(sent.method, sent.path) for sent in github.sent]


@dataclass
class FailsOnUpdate:
    """The fake GitHub, except that `updateRefs` raises `failure` once it's sent."""

    github: Callable[..., Reply]
    failure: Exception

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        reply = self.github(method, url, headers, body, timeout)
        if body is not None and b"updateRefs" in body:
            raise self.failure
        return reply


@pytest.fixture
def deleter(repository, token, outbound, made):
    return GitHubBranchDeleter(repository, token, outbound, timeout=made.TIMEOUT)


@pytest.fixture
def deleter_failing_update(repository, token, github, waits, made):
    def build(failure):
        outbound = Outbound(FailsOnUpdate(github, failure), sleep=waits.append)
        return GitHubBranchDeleter(repository, token, outbound, timeout=made.TIMEOUT)

    return build


@pytest.fixture
def a_delete():
    return Delete
