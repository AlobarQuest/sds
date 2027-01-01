"""Made-up footprints and fake readers for onboarding's readiness checks. Every name is made up.

By default every reader finds the member ready: a fake answers what a test hasn't changed with
what passes.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from sds.checks.result import Answer, Result
from sds.members_and_directives.onboarding_file import onboarding_from
from sds.members_and_directives.readiness_checks import Readers
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_rule import BranchRule, Protection
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.pushed_checks import Ran
from sds.modules.health.answers import HealthAnswer
from sds.modules.https_redirect.reader import REDIRECT_CHECK
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.actors import Actor, ActorKind

NOW = datetime(2026, 12, 18, 9, tzinfo=UTC)
BY = Actor(ActorKind.WARDEN, "Made-up Warden")
HEAD = "a" * 40
DOCKERFILE_TEXT = "FROM registry.example.test/made-up/node@sha256:" + "ab" * 32 + "\n"
APP = "app-resource-1"
DATABASE = "database-resource-1"
STRICT = BranchRule(pull_request=True, behind_refused=True)
MANIFEST = '{"dependencies": {"left-pad": "^1.0.0"}, "devDependencies": {"is-odd": "1.0.0"}}'
CHECKED = Protection(STRICT, (RequiredCheck("tests", None),))

NO_DEPLOY = f"""\
member = "app-a"
owner = "example-owner"
repository = "example-app"
resource = "repository-resource-1"
npm = true
checks_hold_production_secrets = false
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


def answer[T](asked: str, value: T) -> GitHubAnswer[T]:
    return GitHubAnswer(asked, Read.THE_ANSWER, value)


def couldnt(asked, status=None, reason="GitHub answered 403"):
    return GitHubAnswer(asked, Read.COULDNT_CHECK, reason=reason, status=status)


@dataclass
class FakeRepository:
    """GitHub's reads for the member's repository. `files` maps a root file to its answer; a file
    it doesn't name is there. `manifest` is npm's manifest, and `locked` the versions its lock file
    locks, each name asked for at `1.0.0` when it's None."""

    branch: GitHubAnswer[str] = field(default_factory=lambda: answer("branch", "main"))
    head: GitHubAnswer[str] = field(default_factory=lambda: answer("head", HEAD))
    protected: GitHubAnswer[Protection] = field(default_factory=lambda: answer("rule", CHECKED))
    files: dict[str, GitHubAnswer[str]] = field(default_factory=dict)
    manifest: GitHubAnswer[str] = field(default_factory=lambda: answer("manifest", MANIFEST))
    locked: GitHubAnswer[dict[str, str]] | None = None
    asked: list[tuple[str, ...]] = field(default_factory=list)

    def default_branch(self):
        self.asked.append(("default_branch",))
        return self.branch

    def default_branch_head(self):
        self.asked.append(("default_branch_head",))
        return self.head

    def text_at(self, commit, path):
        self.asked.append(("text_at", commit, path))
        return self.files.get(path, answer(path, DOCKERFILE_TEXT))

    def manifest_text(self, commit):
        self.asked.append(("manifest_text", commit))
        return self.manifest

    def locked_versions(self, commit, names):
        self.asked.append(("locked_versions", commit, *names))
        if self.locked is not None:
            return self.locked
        return answer("the lock file", dict.fromkeys(names, "1.0.0"))

    def protection(self, branch):
        self.asked.append(("protection", branch))
        return self.protected


@dataclass
class FakeApp:
    """The app's two addresses, and whether its hosts redirect plain HTTP to HTTPS. Each read
    records the host, and the path where it has one, it was asked."""

    running_commit: RunningCommitAnswer = field(
        default_factory=lambda: RunningCommitAnswer(Report.REPORTED, commit=HEAD)
    )
    health: HealthAnswer = field(default_factory=lambda: HealthAnswer(Answer.PASSED))
    https: Result = field(default_factory=lambda: Result(REDIRECT_CHECK, Answer.PASSED))
    asked: list[tuple[str, ...]] = field(default_factory=list)

    def read_running_commit(self, host, path):
        self.asked.append(("running_commit", host, path))
        return self.running_commit

    def read_health(self, host, path):
        self.asked.append(("health", host, path))
        return self.health

    def read_https(self, host):
        self.asked.append(("https", host))
        return self.https


@dataclass
class FakeDeploys:
    """Whether Release ever deployed the member's app, by the landlord's name. `error`, when given,
    is raised."""

    deployed: bool = False
    error: Exception | None = None

    def before(self, app):
        if self.error is not None:
            raise self.error
        return self.deployed and app == APP


@dataclass
class FakePush:
    """Whether the required checks ran on a branch SDS pushed. Each push records what it was
    given."""

    found: Ran = field(default_factory=lambda: Ran(Answer.PASSED))
    asked: list[tuple[str, tuple[RequiredCheck, ...]]] = field(default_factory=list)

    def ran(self, commit, required):
        self.asked.append((commit, required))
        return self.found


@pytest.fixture
def push():
    return FakePush()


@pytest.fixture
def repository():
    return FakeRepository()


@pytest.fixture
def app():
    return FakeApp()


@pytest.fixture
def deploys():
    return FakeDeploys()


@pytest.fixture
def readers(repository, app, push, deploys):
    return Readers(
        repository=repository,
        running_commit=app.read_running_commit,
        health=app.read_health,
        https=app.read_https,
        pushed_checks=push.ran,
        deployed=deploys.before,
    )
