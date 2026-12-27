"""The onboarding command, run on a made-up footprint file, with a member record in memory, a fake
landlord, and fake readers. Every name and value here is made up."""

from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.checks.result import Result
from sds.identity_and_secrets.landlord_create_reply import Create, CreateAnswer
from sds.members_and_directives.onboard import Onboarding, Step, onboard
from sds.members_and_directives.onboarding_file import (
    checks_hold_secrets_from,
    creates_from,
    onboarding_from,
    takes_over_from,
)
from sds.members_and_directives.readiness_checks import Readers
from sds.members_and_directives.take_over_file import take_over_from
from sds.members_and_directives.take_over_move import moved_from
from sds.modules.health.answers import HealthAnswer
from sds.modules.https_redirect.reader import REDIRECT_CHECK
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answer
from sds.record.member_entries import MemberName
from sds.record.onboarding_approval import latest_proposed
from sds.record.onboarding_entries import OnboardingAnswered
from tests.members_and_directives.readiness.conftest import (
    FakeApp,
    FakeDeploys,
    FakePush,
    FakeRepository,
)
from tests.record.conftest import InMemoryMemberRecord

NOW = datetime(2026, 12, 18, 9, tzinfo=UTC)
PERSON = "Made-up Warden"
WARDEN = Actor(ActorKind.WARDEN, PERSON)
CLIENT = "client-a"
MEMBER = MemberName(client=CLIENT, name="app-a")
CHANGE_MANAGER = "change-manager-a"
CHANGE_MANAGER_HOST = "change-manager-a.example.test"
APP = "app-resource-1"
DATABASE = "database-resource-1"
ENTRY = f"""\
member = "app-a"
owner = "example-owner"
repository = "example-app"
resource = "repository-resource-1"
npm = true
checks_hold_production_secrets = false
commands = ["test", "build"]

[deploys]
app = "{APP}"
running_commit_host = "app.example.test"
running_commit_path = "/commit"
health_host = "app.example.test"
health_path = "/health"
"""
CREATES = f"""\
[creates]
instance_network = "instance-net"
apps_network = "apps-net"
change_manager = {{ port = 8000, cpu_millicores = 500, memory_mib = 256 }}
app = {{ branch = "main", port = 3000, cpu_millicores = 500, memory_mib = 256 }}
databases = {{ {DATABASE} = {{ cpu_millicores = 250, memory_mib = 256 }} }}
"""
FOOTPRINT = (
    ENTRY.replace("npm = true\n", f'npm = true\ndatabases = ["{DATABASE}"]\n') + "\n" + CREATES
)
"""The member's file: onboarding creates its app and its database."""
HOLDS_SECRETS = FOOTPRINT.replace(
    "checks_hold_production_secrets = false", "checks_hold_production_secrets = true"
)
"""The same file, whose checks hold a production secret."""
ANOTHER_DATABASE = "database-resource-2"
WITH_ANOTHER_DATABASE = FOOTPRINT.replace(
    f'databases = ["{DATABASE}"]', f'databases = ["{DATABASE}", "{ANOTHER_DATABASE}"]'
).replace(
    "memory_mib = 256 } }",
    f"memory_mib = 256 }}, {ANOTHER_DATABASE} = {{ cpu_millicores = 250, memory_mib = 256 }} }}",
)
"""The member's file with a database added, which onboarding creates."""
MOVED = FOOTPRINT.replace('health_host = "app.example.test"', 'health_host = "new.example.test"')
"""The member's file with a new health address."""
NO_CREATES = FOOTPRINT.replace(CREATES, CREATES.split("app = ")[0])
"""The member's file, which creates nothing but Change Manager."""


@dataclass
class FakeLandlord:
    """The landlord's three creates. Each ask is kept, and answered created unless `answers`
    names its resource."""

    answers: dict[str, CreateAnswer] = field(default_factory=dict)
    asked: list[tuple[str, object]] = field(default_factory=list)

    def _answer(self, kind, ask):
        self.asked.append((kind, ask))
        created = CreateAnswer(Create.CREATED, resource=ask.resource)
        return self.answers.get(ask.resource, created)

    def create_app(self, ask):
        return self._answer("app", ask)

    def create_database(self, ask):
        return self._answer("database", ask)

    def create_change_manager(self, ask):
        return self._answer("change manager", ask)


@pytest.fixture
def record():
    return InMemoryMemberRecord()


@pytest.fixture
def landlord():
    return FakeLandlord()


@pytest.fixture
def repository():
    return FakeRepository()


@pytest.fixture
def push():
    return FakePush()


@pytest.fixture
def app():
    """Nothing answers at the app's addresses yet: onboarding creates the app, and nothing has
    deployed it."""
    reason = "no answer"
    return FakeApp(
        running_commit=RunningCommitAnswer(Report.COULDNT_CHECK, reason=reason),
        health=HealthAnswer(CheckAnswer.COULDNT_CHECK, reason=reason),
        https=Result(REDIRECT_CHECK, CheckAnswer.COULDNT_CHECK, reason),
    )


@pytest.fixture
def deploys():
    return FakeDeploys()


def deployed(app: FakeApp, deploys: FakeDeploys) -> None:
    """The app's first deploy, by Release: it reports its running commit, is healthy, and
    redirects."""
    deploys.deployed = True
    up = FakeApp()
    app.running_commit, app.health, app.https = up.running_commit, up.health, up.https


@pytest.fixture
def readers(repository, push, app, deploys):
    return Readers(
        repository,
        app.read_running_commit,
        app.read_health,
        app.read_https,
        push.ran,
        deploys.before,
    )


@pytest.fixture
def run(record, landlord, readers):
    """Runs the command's steps on `text`, on `kept`, the text of the landlord's list, and on
    `moved`, that of the app's move, adding to `adds_to`; gives the outcome."""

    def run_with(
        text=FOOTPRINT,
        adds_to=record,
        by=WARDEN,
        readers_given=readers,
        landlord_given=landlord,
        kept=None,
        moved=None,
    ):
        footprint = onboarding_from(text, CLIENT, by, NOW)
        creates = creates_from(text, footprint, CHANGE_MANAGER, CHANGE_MANAGER_HOST)
        parts = Onboarding(adds_to, landlord_given, lambda onboarded: readers_given)
        take_over = take_over_from(kept, takes_over_from(text, footprint, creates), footprint)
        shown = None if moved is None else moved_from(moved)
        holds_secrets = checks_hold_secrets_from(text)
        return onboard(footprint, creates, holds_secrets, parts, take_over, shown)

    return run_with


@pytest.fixture
def onboarded(run, record, landlord):
    """`MEMBER` is onboarded from its file. The landlord's asks from then on are kept."""
    run()
    answer(record)
    assert run().step is Step.ONBOARDED
    landlord.asked.clear()


def answer(record, given=Answer.APPROVE):
    """The client's answer to the onboarding proposed last on `record`."""
    proposed = latest_proposed(record.entries(MEMBER))
    assert proposed is not None
    record.add(
        OnboardingAnswered(
            member=MEMBER,
            by=Actor(ActorKind.PERSON_AT_THE_CLIENT, "Made-up Client"),
            at=NOW,
            fingerprint=proposed.fingerprint,
            answer=given,
        )
    )
