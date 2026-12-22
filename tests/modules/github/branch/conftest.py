"""A branch writer over the read half's fake GitHub, and the replies a round's write meets.

Nothing here is real. The base is the commit the round is built on; the round's commit is the one
GitHub makes from the tree built on the base's tree. `ready` sets up GitHub as it stands before a
write that goes through. The two blobs' SHAs are git's own for their content (`git hash-object`).
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.github.branch_writer import GitHubBranchWriter, Removed, Written, round_branch
from sds.orchestrator.work_name import work_name

WORK = work_name("add a request: the contact form", datetime(2026, 12, 18, 9, 0, tzinfo=UTC))
ROUND = 1
BASE = "a" * 40
BASE_TREE = "1" * 40
TREE = "2" * 40
COMMIT = "3" * 40
OTHER_TREE = "4" * 40
ELSEWHERE = "5" * 40
THEIRS = "6" * 40
BASES_PARENT = "9" * 40
HELLO = b"hello\n"
HELLO_BLOB = "ce013625030ba8dba906f756967f9e9ca394464a"
EMPTY_BLOB = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


class Round:
    """Paths, inputs, and GitHub's bodies for a round's write to `example-owner/example-app`."""

    REPO = "/repos/example-owner/example-app"
    GIT = f"{REPO}/git"
    WORK = WORK
    ROUND = ROUND
    BRANCH = round_branch(WORK, ROUND)
    MESSAGE = "Round 1 of the contact form"
    BASE = BASE
    BASE_TREE = BASE_TREE
    TREE = TREE
    COMMIT = COMMIT
    OTHER_TREE = OTHER_TREE
    ELSEWHERE = ELSEWHERE
    THEIRS = THEIRS
    HELLO = HELLO
    HELLO_BLOB = HELLO_BLOB
    EMPTY_BLOB = EMPTY_BLOB
    CHANGES = (
        Written("src/hello.txt", HELLO, "100644"),
        Written("bin/run", b"", "100755"),
        Removed("old/notes.txt"),
    )
    READ_BASE = f"{GIT}/commits/{BASE}"
    BLOBS = f"{GIT}/blobs"
    TREES = f"{GIT}/trees"
    COMMITS = f"{GIT}/commits"
    REFS = f"{GIT}/refs"
    READ_REF = f"{GIT}/ref/heads/{BRANCH}"

    @staticmethod
    def created(body):
        return Reply(201, json.dumps(body).encode())

    @staticmethod
    def refused(status, message="Reference already exists"):
        return Reply(status, json.dumps({"message": message}).encode())

    @staticmethod
    def commit(sha, tree=TREE, *parents):
        """GitHub's body for a commit of the Git database, as created and as read."""
        return {
            "sha": sha,
            "url": "https://api.github.com/made-up",
            "message": "made up",
            "tree": {"sha": tree, "url": "https://api.github.com/made-up"},
            "parents": [
                {"sha": parent, "url": "https://api.github.com/made-up"} for parent in parents
            ],
        }

    @staticmethod
    def ref(commit, branch=BRANCH, kind="commit"):
        return {
            "ref": f"refs/heads/{branch}",
            "node_id": "made-up-node",
            "url": "https://api.github.com/made-up",
            "object": {"type": kind, "sha": commit, "url": "https://api.github.com/made-up"},
        }

    @classmethod
    def ready(cls, github, *, ref=None):
        """GitHub before a write that goes through, its reference request answered by `ref`."""
        github.on(cls.READ_BASE, cls.commit(BASE, BASE_TREE, BASES_PARENT))
        github.on(
            cls.BLOBS,
            cls.created({"sha": HELLO_BLOB, "url": "https://api.github.com/made-up"}),
            cls.created({"sha": EMPTY_BLOB, "url": "https://api.github.com/made-up"}),
        )
        github.on(cls.TREES, cls.created({"sha": TREE, "truncated": False, "tree": []}))
        github.on(cls.COMMITS, cls.created(cls.commit(COMMIT, TREE, BASE)))
        github.on(cls.REFS, cls.created(cls.ref(COMMIT)) if ref is None else ref)

    @classmethod
    def on_head(cls, github, head, tree=TREE, *parents):
        """The branch exists at `head`, a commit of `tree` with `parents`."""
        github.on(cls.READ_REF, cls.ref(head))
        github.on(f"{cls.GIT}/commits/{head}", cls.commit(head, tree, *parents))

    @staticmethod
    def methods(github):
        return [(sent.method, sent.path) for sent in github.sent]

    @staticmethod
    def body(github, path):
        """The JSON body of each POST sent to `path`, in turn."""
        return [json.loads(sent.body) for sent in github.sent if sent.path == path]

    @classmethod
    def ref_requests(cls, github):
        return [sent for sent in github.sent if (sent.method, sent.path) == ("POST", cls.REFS)]


@dataclass
class FailsOnRef:
    """The fake GitHub, except that the reference request raises `failure` once it's sent."""

    github: Callable[..., Reply]
    failure: Exception

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        reply = self.github(method, url, headers, body, timeout)
        if method == "POST" and url.endswith("/git/refs"):
            raise self.failure
        return reply


@pytest.fixture
def branch_writer(repository, token, outbound, made):
    return GitHubBranchWriter(repository, token, outbound, timeout=made.TIMEOUT)


@pytest.fixture
def writer_failing_ref(repository, token, github, waits, made):
    def build(failure):
        outbound = Outbound(FailsOnRef(github, failure), sleep=waits.append)
        return GitHubBranchWriter(repository, token, outbound, timeout=made.TIMEOUT)

    return build


@pytest.fixture
def write_round(branch_writer):
    """Writes `Round`'s round, with any input given in place of its own."""

    def write(writer=branch_writer, **given):
        inputs = {
            "work": WORK,
            "round": ROUND,
            "base": BASE,
            "message": Round.MESSAGE,
            "changes": Round.CHANGES,
        }
        return writer.write_round(**(inputs | given))

    return write


@pytest.fixture
def a_round():
    return Round
