"""Update's readiness through the real GitHub reader, over a made-up GitHub: setups the later stages
can't serve don't pass, and one they can does."""

import json

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.members_and_directives.readiness_checks import Readers, readiness_of
from sds.modules.github.reader import GitHubReader
from sds.modules.github.repository import Repository
from tests.members_and_directives.readiness.conftest import NO_DEPLOY, FakeDeploys, footprint
from tests.modules.github.conftest import COMMIT, MADE_UP_TOKEN, FakeGitHub, Made

LOCK = Made.lock({"node_modules/left-pad": {"version": "1.3.0"}})


@pytest.fixture
def github():
    """A member's repository that the later stages can serve."""
    github = FakeGitHub()
    github.on(Made.REPO, Made.repository("main"))
    github.on(f"{Made.REPO}/git/ref/heads/main", Made.ref(COMMIT))
    github.on(f"{Made.REPO}/branches/main", {"name": "main", "protected": True})
    github.on(f"{Made.REPO}/rules/branches/main", Reply(200, b"[]"), per_page=100)
    on_rule(github, approvals=0)
    on_manifest(github, dependencies={"left-pad": "^1.3.0"})
    Made.on_lock(github, COMMIT, Made.contents(LOCK))
    return github


def on_rule(github, approvals):
    protection = {
        "required_status_checks": Made.protection("tests"),
        "required_pull_request_reviews": {"required_approving_review_count": approvals},
    }
    github.on(f"{Made.REPO}/branches/main/protection", protection)


def on_manifest(github, **manifest):
    Made.on_manifest(github, COMMIT, Made.manifest_contents(json.dumps(manifest)))


@pytest.fixture
def update(github, app, push):
    def run():
        outbound = Outbound(github, sleep=lambda seconds: None)
        reader = GitHubReader(
            Repository("example-owner", "example-app"),
            SecretValue(MADE_UP_TOKEN),
            outbound,
            timeout=Made.TIMEOUT,
        )
        readers = Readers(
            reader,
            app.read_running_commit,
            app.read_health,
            app.read_https,
            push.ran,
            FakeDeploys().before,
        )
        return readiness_of(footprint(NO_DEPLOY), frozenset(), False, readers).features[0].answer

    return run


def test_a_setup_the_later_stages_can_serve_passes(update):
    assert update() is Answer.PASSED


def test_a_required_review_fails(update, github):
    on_rule(github, approvals=1)
    assert update() is Answer.FAILED


@pytest.mark.parametrize(
    "manifest",
    [
        {"workspaces": ["a"], "dependencies": {"left-pad": "^1.3.0"}},
        {"dependencies": {"left-pad": ">=1"}},
    ],
    ids=["workspaces", "a loose version"],
)
def test_a_manifest_make_cant_update_fails(update, github, manifest):
    on_manifest(github, **manifest)
    assert update() is Answer.FAILED


def test_a_lock_file_that_doesnt_lock_a_dependency_fails(update, github):
    Made.on_lock(github, COMMIT, Made.contents(Made.lock({})))
    assert update() is Answer.FAILED


def test_a_lock_file_whose_large_blob_cant_be_read_is_couldnt_check(update, github):
    sent = Made.contents(LOCK) | {"encoding": "none", "content": ""}
    Made.on_lock(github, COMMIT, sent)
    assert update() is Answer.COULDNT_CHECK
