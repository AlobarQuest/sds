"""Made-up footprints and fake readers for onboarding's readiness checks. Every name is made up.

By default every reader finds the member ready: a fake answers what a test hasn't changed with
what passes.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.onboarding_file import onboarding_from
from sds.members_and_directives.readiness_checks import Readers
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_rule import BranchRule, Protection, RequiredCheck
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.actors import Actor, ActorKind

NOW = datetime(2026, 12, 18, 9, tzinfo=UTC)
BY = Actor(ActorKind.WARDEN, "Made-up Warden")
HEAD = "a" * 40
APP = "app-resource-1"
DATABASE = "database-resource-1"
STRICT = BranchRule(pull_request=True, behind_refused=True)
CHECKED = Protection(STRICT, (RequiredCheck("tests", None),))

NO_DEPLOY = f"""\
member = "app-a"
owner = "example-owner"
repository = "example-app"
resource = "repository-resource-1"
npm = true
databases = ["{DATABASE}"]
"""
DEPLOYS = f"""\
[deploys]
app = "{APP}"
running_commit_host = "app.example.test"
running_commit_path = "/commit"
health_host = "app.example.test"
health_path = "/health"
"""
MIGRATIONS = f"""\
[migrations]
command = "migrate"
path = "db/migrations"
databases = ["{DATABASE}"]
"""


def footprint(text):
    return onboarding_from(text, "client-a", BY, NOW)


def answer(asked, value):
    return GitHubAnswer(asked, Read.THE_ANSWER, value)


def couldnt(asked, status=None, reason="GitHub answered 403"):
    return GitHubAnswer(asked, Read.COULDNT_CHECK, reason=reason, status=status)


@dataclass
class FakeRepository:
    """GitHub's reads for the member's repository. `files` maps a root file to its answer; a file
    it doesn't name is there."""

    branch: GitHubAnswer[str] = field(default_factory=lambda: answer("branch", "main"))
    head: GitHubAnswer[str] = field(default_factory=lambda: answer("head", HEAD))
    protected: GitHubAnswer[Protection] = field(default_factory=lambda: answer("rule", CHECKED))
    files: dict[str, GitHubAnswer[str]] = field(default_factory=dict)
    asked: list[tuple[str, ...]] = field(default_factory=list)

    def default_branch(self):
        self.asked.append(("default_branch",))
        return self.branch

    def default_branch_head(self):
        self.asked.append(("default_branch_head",))
        return self.head

    def file_at(self, commit, path):
        self.asked.append(("file_at", commit, path))
        return self.files.get(path, answer(path, path))

    def protection(self, branch):
        self.asked.append(("protection", branch))
        return self.protected


@dataclass
class FakeLandlordsList:
    answers: dict[str, object] = field(default_factory=dict)
    asked: list[str] = field(default_factory=list)

    def on_the_list(self, database):
        self.asked.append(database)
        return self.answers.get(database, Answer.PASSED)


@dataclass
class FakeApp:
    """The app's two addresses. Each read records the host and path it was asked."""

    running_commit: RunningCommitAnswer = field(
        default_factory=lambda: RunningCommitAnswer(Report.REPORTED, commit=HEAD)
    )
    health: HealthAnswer = field(default_factory=lambda: HealthAnswer(Answer.PASSED))
    asked: list[tuple[str, str, str]] = field(default_factory=list)

    def read_running_commit(self, host, path):
        self.asked.append(("running_commit", host, path))
        return self.running_commit

    def read_health(self, host, path):
        self.asked.append(("health", host, path))
        return self.health


@pytest.fixture
def repository():
    return FakeRepository()


@pytest.fixture
def landlords_list():
    return FakeLandlordsList()


@pytest.fixture
def app():
    return FakeApp()


@pytest.fixture
def readers(repository, landlords_list, app):
    return Readers(
        repository=repository,
        landlords_list=landlords_list,
        running_commit=app.read_running_commit,
        health=app.read_health,
    )
