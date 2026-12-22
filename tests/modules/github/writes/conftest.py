"""A writer over the read half's fake GitHub, and the replies a write meets. Nothing here is real.

The verified commit is the default branch's commit Verify saw; the candidate is the commit Verify
checked, built on it. `ready` sets up GitHub as it stands before a write that should go through.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass

import pytest

from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.modules.github.writer import GitHubWriter

BRANCH = "main"
VERIFIED = "a" * 40
CANDIDATE = "b" * 40
ELSEWHERE = "c" * 40
HEAD = "sds/0123456789abcdef0123/round-1"


class Write:
    """Paths and bodies for a write to `example-owner/example-app`'s default branch."""

    REPO = "/repos/example-owner/example-app"
    BRANCH = BRANCH
    VERIFIED = VERIFIED
    CANDIDATE = CANDIDATE
    ELSEWHERE = ELSEWHERE
    HEAD = HEAD
    READ_REF = f"{REPO}/git/ref/heads/{BRANCH}"
    WRITE_REF = f"{REPO}/git/refs/heads/{BRANCH}"
    BRANCH_RULE = f"{REPO}/branches/{BRANCH}"

    @staticmethod
    def ref(commit, branch=BRANCH, kind="commit"):
        return {
            "ref": f"refs/heads/{branch}",
            "node_id": "made-up-node",
            "url": "https://api.github.com/made-up",
            "object": {"type": kind, "sha": commit, "url": "https://api.github.com/made-up"},
        }

    @staticmethod
    def refused(status, message="Update is not a fast forward"):
        return Reply(status, json.dumps({"message": message}).encode())

    @classmethod
    def on_default_branch(cls, github, branch=BRANCH, protected=False):
        """The repository names `branch` its default, which GitHub says is protected or not."""
        github.on(cls.REPO, {"full_name": "example-owner/example-app", "default_branch": branch})
        github.on(f"{cls.REPO}/branches/{branch}", {"name": branch, "protected": protected})

    @classmethod
    def on_tip(cls, github, *commits):
        """The default branch's commit, one reply per read, in turn."""
        github.on(cls.READ_REF, *[cls.ref(commit) for commit in commits])

    @classmethod
    def on_ancestry(cls, github, ancestor, descendant, *, is_ancestor):
        status, base = ("ahead", ancestor) if is_ancestor else ("behind", descendant)
        github.on(
            f"{cls.REPO}/compare/{ancestor}...{descendant}",
            {"status": status, "merge_base_commit": {"sha": base}},
        )

    @classmethod
    def on_write(cls, github, *replies):
        github.on(cls.WRITE_REF, *replies)

    @classmethod
    def ready(cls, github, *tips):
        """GitHub before a write that goes through: the branch at the verified commit, the
        candidate built on it and not yet held. `tips` are the reads after the first, in turn."""
        cls.on_default_branch(github)
        cls.on_tip(github, VERIFIED, *tips)
        cls.on_ancestry(github, CANDIDATE, VERIFIED, is_ancestor=False)
        cls.on_ancestry(github, VERIFIED, CANDIDATE, is_ancestor=True)

    @staticmethod
    def methods(github):
        return [(sent.method, sent.path) for sent in github.sent]

    @classmethod
    def read_after_the_write(cls, github):
        """Whether the branch was read again after the write was sent."""
        sent = cls.methods(github)
        return ("GET", cls.READ_REF) in sent[sent.index(("PATCH", cls.WRITE_REF)) :]

    @classmethod
    def writes(cls, github):
        return [sent for sent in github.sent if sent.method != "GET"]


@dataclass
class FailsOnWrite:
    """The fake GitHub, except that a write raises `failure` once it has been sent."""

    github: Callable[..., Reply]
    failure: Exception

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        reply = self.github(method, url, headers, body, timeout)
        if method != "GET":
            raise self.failure
        return reply


@pytest.fixture
def writer_failing_writes(repository, token, github, waits, made):
    def build(failure):
        outbound = Outbound(FailsOnWrite(github, failure), sleep=waits.append)
        return GitHubWriter(repository, token, outbound, timeout=made.TIMEOUT)

    return build


@pytest.fixture
def writer(repository, token, outbound, made):
    return GitHubWriter(repository, token, outbound, timeout=made.TIMEOUT)


@pytest.fixture
def write():
    return Write
