"""Onboarding's branch over the read half's fake GitHub: its push, its checks, and its delete.
Nothing here is real. The clock moves only when the wait sleeps."""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.branch_deleter import GitHubBranchDeleter
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.branch_writer import onboarding_branch
from sds.modules.github.onboarding_brancher import GitHubOnboardingBrancher
from sds.modules.github.pushed_checks import PushedChecks
from sds.modules.github.repository import Repository
from tests.modules.github.branch_delete.conftest import Delete
from tests.modules.github.conftest import COMMIT, Made

BRANCH = onboarding_branch(Repository("example-owner", "example-app"), COMMIT)
REFS = f"{Made.REPO}/git/refs"
READ_REF = f"{Made.REPO}/git/ref/heads/{BRANCH}"
SUITES = f"{Made.REPO}/commits/{COMMIT}/check-suites"
TESTS = RequiredCheck("tests", None)


def created(commit=COMMIT, branch=BRANCH):
    return Reply(201, json.dumps(Made.ref(commit, branch)).encode())


def exists():
    return Reply(422, b'{"message": "Reference already exists"}')


def suite(
    number=1,
    branch: str | None = BRANCH,
    status="completed",
    slug: str | None = "github-actions",
    commit=COMMIT,
):
    app = None if slug is None else {"id": Made.APP_ID, "slug": slug}
    return {
        "id": number,
        "head_branch": branch,
        "head_sha": commit,
        "status": status,
        "conclusion": None,
        "app": app,
    }


def suites(*listed):
    return {"total_count": len(listed), "check_suites": list(listed)}


def on_suites(github, *pages, before=()):
    """GitHub's check suites for the commit: those `before` the push, and then one reply for each
    read of them, in turn."""
    github.on(SUITES, suites(*before), *pages, per_page=100, page=1)


def on_runs(github, *replies, number=1):
    path = f"{Made.REPO}/check-suites/{number}/check-runs"
    github.on(path, *replies, filter="latest", per_page=100, page=1)


def updates(github):
    """The deletes sent."""
    return Delete.updates(github)


@pytest.fixture
def pushes(github):
    """GitHub takes the push and the delete."""
    github.on(REFS, created())
    Delete.ready(github)


@pytest.fixture
def brancher(repository, token, outbound):
    return GitHubOnboardingBrancher(repository, token, outbound, timeout=Made.TIMEOUT)


class Around:
    """What the wait is given: a clock its sleeps move, the Warden's stop, and what it says."""

    def __init__(self):
        self.now = 0.0
        self.said = []
        self.clear = [True]

    def sleep(self, seconds):
        self.now += seconds

    def may_act(self):
        """The stop's readings, in turn; the last holds from then on."""
        return self.clear.pop(0) if len(self.clear) > 1 else self.clear[0]


@pytest.fixture
def around():
    return Around()


@pytest.fixture
def pushed_checks(repository, token, outbound, reader, brancher, around):
    return PushedChecks(
        repository=repository,
        brancher=brancher,
        reader=reader,
        deleter=GitHubBranchDeleter(repository, token, outbound, timeout=Made.TIMEOUT),
        may_act=around.may_act,
        says=around.said.append,
        sleep=around.sleep,
        clock=lambda: around.now,
    )
