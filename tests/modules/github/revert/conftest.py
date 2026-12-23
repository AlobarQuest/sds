"""A revert writer over the read half's fake GitHub, and the replies a rollback meets.

Nothing here is real. GitHub's GraphQL endpoint takes the repository's read and `updateRefs` at one
path, so `ready` answers them in turn, and the default branch and the rollback's own branch are read
at paths of their own. The fake answers by path, so the commit create, a POST to
`git/commits`, and a commit's read, a GET of `git/commits/<sha>`, are told apart by their paths.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.github.revert_writer import GitHubRevertWriter, Rollback

WORK = "add a request: the contact form"
MERGED = "4" * 40
BEFORE = "5" * 40
REVERT = "7" * 40
THEIRS = "6" * 40
# The tree of the commit before the merge, which the revert commit holds.
TREE = "e" * 40
MERGED_TREE = "f" * 40
# The merged commit's second parent: the work's own commit.
WORKS_COMMIT = "8" * 40
REPOSITORY_ID = "R_made-up-node-id"
# The branch the revert is written on, as `branch_writer.revert_branch` shapes it.
BRANCH = f"sds/{'c' * 20}/revert-1"
NOT_THERE = Reply(404, b'{"message": "Not Found"}')


class Revert:
    """Paths, inputs, and GitHub's bodies for a rollback in `example-owner/example-app`."""

    REPO = "/repos/example-owner/example-app"
    GRAPHQL = "/graphql"
    WORK = WORK
    MERGED = MERGED
    BEFORE = BEFORE
    REVERT = REVERT
    THEIRS = THEIRS
    TREE = TREE
    MERGED_TREE = MERGED_TREE
    WORKS_COMMIT = WORKS_COMMIT
    REPOSITORY_ID = REPOSITORY_ID
    BRANCH = BRANCH
    ROLLBACK = Rollback(WORK, MERGED, BEFORE, BRANCH)
    READ_REF = f"{REPO}/git/ref/heads/main"
    READ_BRANCH = f"{REPO}/git/ref/heads/{BRANCH}"
    COMMITS = f"{REPO}/git/commits"

    @staticmethod
    def repository(node_id=REPOSITORY_ID, default_branch="main"):
        ref = None if default_branch is None else {"name": default_branch}
        return {"data": {"repository": {"id": node_id, "defaultBranchRef": ref}}}

    UPDATED = {"data": {"updateRefs": {"clientMutationId": None}}}

    @staticmethod
    def errors(*types, message="made-up refusal"):
        """GitHub's GraphQL refusal: one error for each type, `None` for an error with no type."""
        listed = [{"message": message} | ({} if kind is None else {"type": kind}) for kind in types]
        return {"data": {"updateRefs": None}, "errors": listed}

    @staticmethod
    def ref(commit, branch="main"):
        return {
            "ref": f"refs/heads/{branch}",
            "node_id": "made-up-node",
            "url": "https://api.github.com/made-up",
            "object": {"type": "commit", "sha": commit, "url": "https://api.github.com/made-up"},
        }

    @classmethod
    def head(cls, holds, branch):
        """The read of `branch`, which holds a commit, or None when it isn't there, or a reply."""
        if holds is None:
            return NOT_THERE
        return holds if isinstance(holds, Reply) else cls.ref(holds, branch)

    @staticmethod
    def commit(sha, tree, *parents):
        """A commit, as GitHub's Git database gives it."""
        return {
            "sha": sha,
            "url": "https://api.github.com/made-up",
            "message": "made-up message",
            "tree": {"sha": tree, "url": "https://api.github.com/made-up"},
            "parents": [
                {"sha": parent, "url": "https://api.github.com/made-up"} for parent in parents
            ],
        }

    @classmethod
    def created(cls, sha=REVERT, tree=TREE, parents=(MERGED,)):
        return Reply(201, json.dumps(cls.commit(sha, tree, *parents)).encode())

    @classmethod
    def ready(
        cls,
        github,
        *written,
        default=MERGED,
        update=None,
        created=None,
        merged=None,
        repository=None,
    ):
        """GitHub before a rollback: its repository's read, then `updateRefs` answered by `update`;
        what the rollback's branch holds, `written` in turn, each a commit, a reply, or None for no
        such branch, as at first; the `default` branch's head, the merged commit, or a reply; both
        commits; and the commit create answered by `created`."""
        first = cls.repository() if repository is None else repository
        github.on(cls.GRAPHQL, first, cls.UPDATED if update is None else update)
        github.on(cls.READ_BRANCH, *[cls.head(each, cls.BRANCH) for each in written or (None,)])
        github.on(cls.READ_REF, cls.head(default, "main"))
        merged_commit = cls.commit(MERGED, MERGED_TREE, BEFORE, WORKS_COMMIT)
        github.on(f"{cls.COMMITS}/{MERGED}", merged_commit if merged is None else merged)
        github.on(f"{cls.COMMITS}/{BEFORE}", cls.commit(BEFORE, TREE, "9" * 40))
        github.on(cls.COMMITS, cls.created() if created is None else created)

    @classmethod
    def on_revert(cls, github, sha=REVERT, tree=TREE, *parents):
        """The commit `sha`, of `tree` on `parents`, the merged commit when none is given, as the
        Git database gives it."""
        github.on(f"{cls.COMMITS}/{sha}", cls.commit(sha, tree, *(parents or (MERGED,))))

    @staticmethod
    def graphql(github):
        """The JSON body of each request sent to GitHub's GraphQL endpoint, in turn."""
        return [json.loads(sent.body) for sent in github.sent if sent.path == "/graphql"]

    @classmethod
    def updates(cls, github):
        return [body for body in cls.graphql(github) if "updateRefs" in body["query"]]

    @classmethod
    def creates(cls, github):
        return [
            json.loads(sent.body)
            for sent in github.sent
            if (sent.method, sent.path) == ("POST", cls.COMMITS)
        ]

    @classmethod
    def writes(cls, github):
        """Every request sent that could write: a commit create or an `updateRefs`."""
        return cls.creates(github) + cls.updates(github)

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
def writer(repository, token, outbound, made):
    return GitHubRevertWriter(repository, token, outbound, timeout=made.TIMEOUT)


@pytest.fixture
def writer_failing_update(repository, token, github, waits, made):
    def build(failure):
        outbound = Outbound(FailsOnUpdate(github, failure), sleep=waits.append)
        return GitHubRevertWriter(repository, token, outbound, timeout=made.TIMEOUT)

    return build


@pytest.fixture
def a_revert():
    return Revert


@pytest.fixture
def roll_back(writer, a_revert):
    """Rolls back the work's merge, as the work names it."""

    def run():
        return writer.roll_back(a_revert.ROLLBACK)

    return run
