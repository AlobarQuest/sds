"""An instance wired from a made-up settings file and made-up outside parts: a record in memory, a
made-up alert-hub, a made-up npm registry and GitHub behind one made-up sender, the real landlord
caller over the identity tests' stand-in landlord, and made-up members and repositories. Nothing
here is real, and nothing reaches the network."""

import logging
import threading
from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from functools import partial

import pytest
import structlog

from sds.checks.result import Answer
from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.landlord import LandlordCaller
from sds.identity_and_secrets.landlord_migrate import MigrateCaller
from sds.identity_and_secrets.landlord_replies import Asker
from sds.identity_and_secrets.landlord_restart import RestartCaller
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placing_turn import PlacingTurn
from sds.identity_and_secrets.secret_ages import Changed, ChangedAnswer
from sds.identity_and_secrets.values import fingerprint_of
from sds.instance import wiring
from sds.instance.instance_secrets import store_for, temporaries_for, writer_for
from sds.instance.member_stations import MemberRepository
from sds.instance.off_the_loop import THREAD, ReporterOffTheLoop
from sds.instance.outside_settings import (
    ALERT_HUB_TOKEN_SECRET,
    CHANGE_MANAGER_CREDENTIAL_SECRET,
    RECORD_PASSWORD_SECRET,
)
from sds.instance.reporting import NamedLane, SaysWhereItLooked
from sds.instance.run_settings import MODEL_SECRET
from sds.instance.runner_health import TimedLane
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import Outside, wire
from sds.members_and_directives.coverage import Known
from sds.members_and_directives.footprint import Databases
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.members_and_directives.people import Portfolio
from sds.modules.bitwarden.settings import CLIENT_PROJECT, ORGANIZATION, SDS_PROJECT
from sds.modules.github.repository import Repository
from sds.orchestrator.stop import Switch
from sds.record.engine import open_engine
from sds.record.member_entries import MemberName
from sds.record.onboardings import Onboardings
from tests.fakes.bitwarden.conftest import FakeSdk, a_token, secret
from tests.identity_and_secrets.landlord.conftest import (
    EXPECTED,
    RESOURCE_NAME,
    Placed,
    StandInLandlord,
    to_the_landlord,
)
from tests.identity_and_secrets.landlord.conftest import HOST as LANDLORD_HOST
from tests.instance.conftest import MADE_UP_TOKEN
from tests.instance.start.conftest import values
from tests.intake.npm.conftest import CLIENT, MEMBER, MadeUpDependencies
from tests.members_and_directives.backup.conftest import MadeUpBackups
from tests.modules.npm_registry.conftest import latest
from tests.modules.running_commit.conftest import FakeApp
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord

__all__ = ["values"]

START = datetime(2026, 12, 15, 12, tzinfo=UTC)
MADE_UP_PASSWORD = "made-up-record-password"
MADE_UP_CREDENTIAL = "made-up-change-manager-credential"
CREDENTIAL = ChangeManagerCredential([fingerprint_of(MADE_UP_CREDENTIAL)])
# Port 1 on this machine: nothing answers there, and the wired parts never open it.
UNOPENED = "postgresql://someone@127.0.0.1:1/sds_test_unopened"
IMAGE = "registry.example.test/sds/npm@sha256:" + "a" * 64


class RecordOfWork(InMemoryRecord):
    """The record in memory, listing its works. An exception in `raises` is raised in place of the
    list."""

    def __init__(self):
        super().__init__()
        self.raises = None

    def works(self):
        if self.raises is not None:
            raise self.raises
        return tuple(dict.fromkeys(entry.work for entry in self.kept))


class SettableStop:
    def __init__(self):
        self.switch = Switch.CLEAR

    def ask(self, stage):
        return self.switch


class NoReplyYet:
    """A person who hasn't answered yet."""

    def call(self, asked):
        return None


class NothingCovers:
    """What's known of the member: no directive, and no house rule covers any kind of change."""

    def read(self, client, member):
        return MEMBER, Known(
            directives=(),
            house_rule_kinds={rule.number: frozenset() for rule in HOUSE_RULES},
            turned_off=(),
        )


class NoLimits:
    def limits(self, member):
        return MEMBER, ()


class NotRead:
    """A footprint reader that the tests' work never reaches."""

    def release_part(self, member):
        raise AssertionError("the footprint's Release part was read")

    def make_part(self, member):
        raise AssertionError("the footprint's Make part was read")


class NoDatabase:
    """The member's footprint names no database, so house rule 5's lane starts no work."""

    def databases(self, member):
        return MEMBER, Databases(MEMBER)


class OneRepository:
    """The member's GitHub repository, `EXPECTED`, which the stand-in landlord names
    `RESOURCE_NAME`. Another member's is refused."""

    def repository_of(self, member):
        if member != MemberName(client=CLIENT.name, name=MEMBER.name):
            raise LookupError("another member's repository")
        owner, name = EXPECTED.split("/")
        return MemberRepository(Repository(owner, name), RESOURCE_NAME)


class FreshAges:
    """Every secret changed just now, so neither house rule 2's lane nor the client ages lane
    reports one."""

    client = CLIENT

    def changed_at(self, name):
        return ChangedAnswer(name, Changed.AT, at=datetime.now(UTC))


class NeverSent:
    """A model adapter the tests' work never reaches."""

    def send(self, conversation, /, *, most_cost=None):
        raise AssertionError("a model was sent a conversation")


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def later(self, seconds):
        self.now += timedelta(seconds=seconds)


def let_the_work_off_the_loop_finish():
    """Wait for each piece of work that `off_the_loop.on_a_thread` started to end."""
    for thread in threading.enumerate():
        if thread.name == THREAD:
            thread.join(timeout=5)


@pytest.fixture
def settings_file(tmp_path, values):
    path = tmp_path / "configuration.toml"
    path.write_text("".join(f"{name} = {value}\n" for name, value in values.items()))
    return path


@pytest.fixture
def settings(settings_file):
    return read_the_instances_settings(settings_file)


@pytest.fixture
def registry():
    """The made-up npm registry: left-pad's latest is 1.4.0, one later than the locked 1.3.0."""
    fake = FakeApp()
    fake.answer(latest("left-pad", "1.4.0"))
    return fake


@pytest.fixture
def record():
    return RecordOfWork()


@pytest.fixture
def member_record():
    return InMemoryMemberRecord()


@pytest.fixture
def stop():
    return SettableStop()


@pytest.fixture
def dependencies():
    return MadeUpDependencies()


@pytest.fixture
def landlord():
    return StandInLandlord()


@pytest.fixture
def landlord_caller(landlord):
    return LandlordCaller(LANDLORD_HOST, Placed(), to_the_landlord(landlord), timeout=5.0)


@pytest.fixture
def backups():
    """The landlord's backup caller, which stores every backup asked for."""
    return MadeUpBackups(now=START)


class NoRolePasswords:
    """A landlord's role password caller that no test here asks."""

    def change(self, resource, verifier):
        raise AssertionError("a role's password was asked to change")


@pytest.fixture
def outside(
    record,
    member_record,
    stop,
    sender,
    registry,
    dependencies,
    landlord,
    landlord_caller,
    settings,
    bitwarden,
    backups,
):
    known = NotRead()
    return Outside(
        record=record,
        engine=open_engine(UNOPENED),
        member_record=member_record,
        members=lambda: Portfolio(CLIENT, [MEMBER]),
        onboardings=Onboardings(CLIENT.name, member_record, member_record),
        stop=stop,
        person=NoReplyYet(),
        sender=sender,
        outbound=Outbound(registry, sleep=lambda seconds: None),
        npm=lambda tokens, clock: dependencies,
        whats_known=NothingCovers(),
        version_limits=NoLimits(),
        release_parts=known,
        make_parts=known,
        databases=NoDatabase(),
        launch_image=IMAGE,
        landlord=landlord_caller,
        restarts=RestartCaller(
            Asker(LANDLORD_HOST, Placed(), to_the_landlord(landlord), timeout=5.0)
        ),
        backups=backups,
        migrations=MigrateCaller(
            Asker(LANDLORD_HOST, Placed(), to_the_landlord(landlord), timeout=5.0)
        ),
        repositories=OneRepository(),
        ages=FreshAges(),
        client_ages=FreshAges(),
        store=bitwarden.store(settings),
        writer=writer_for(settings, bitwarden.token, sdk=bitwarden.factory),
        temporaries=temporaries_for(settings, bitwarden.token, sdk=bitwarden.factory),
        role_passwords=NoRolePasswords(),
        signs_in=lambda value: Answer.PASSED,
        set_aside=tuple,
        rotation_turn=nullcontext,
        model=NeverSent(),
    )


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture(autouse=True)
def the_turn_on_the_tests_clock(monkeypatch, clock):
    """A rotation's first switch waits three minutes, by the tests' clock."""
    turn = partial(PlacingTurn, lambda: clock().timestamp())
    monkeypatch.setattr(wiring, "PlacingTurn", turn)


@pytest.fixture
def wired(settings, outside, clock):
    return wire(settings, outside, clock=clock, credential=CREDENTIAL)


def changed(outside, **parts):
    return replace(outside, **parts)


@pytest.fixture(autouse=True)
def logging_as_it_was():
    """`main` configures structlog, and the server's configuration the root logger, on this test's
    stdout; each test leaves both as it found them."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    structlog.reset_defaults()
    root.handlers[:] = handlers
    root.setLevel(level)


def named(*reporters):
    """The runner's lanes: each of `reporters`, under a made-up name of its own."""
    return tuple(
        NamedLane(f"made-up lane {number}", reporter) for number, reporter in enumerate(reporters)
    )


def unwrapped(lane):
    """The lane itself, from inside what holds its name, runs it off the loop, times it, and says
    where it looked."""
    held = lane.reporter
    if isinstance(held, ReporterOffTheLoop):
        held = held.reporter
    if isinstance(held, TimedLane):
        held = held.lane
    return held.lane if isinstance(held, SaysWhereItLooked) else held


class MadeUpBitwarden:
    """A made-up Bitwarden for the instance's three secrets, under the real `BitwardenStore`: a
    fake SDK that holds the record's password, alert-hub's token, and Change Manager's credential
    in SDS's own project for the client, and the model's credential in the client's other project,
    changed just now, read with a made-up token placed in `directory` as the landlord places it."""

    def __init__(self, settings, directory):
        self.organization = settings.value_of(ORGANIZATION)
        self.project = settings.value_of(SDS_PROJECT)
        self.sdk = FakeSdk()
        self.token = directory / "bitwarden-token"
        self.token.write_text(a_token().reveal())
        self.token.chmod(0o400)
        self.hold(settings.value_of(RECORD_PASSWORD_SECRET), MADE_UP_PASSWORD)
        self.hold(settings.value_of(ALERT_HUB_TOKEN_SECRET), MADE_UP_TOKEN)
        self.hold(settings.value_of(CHANGE_MANAGER_CREDENTIAL_SECRET), MADE_UP_CREDENTIAL)
        model_id = settings.value_of(MODEL_SECRET)
        self.sdk.replies[model_id] = secret(
            model_id, self.organization, settings.value_of(CLIENT_PROJECT)
        )

    def hold(self, secret_id, value):
        self.sdk.replies[secret_id] = secret(secret_id, self.organization, self.project, value)

    def reads(self):
        return [call[1][0] for call in self.sdk.calls if call[0] == "get"]

    def factory(self, api, identity):
        return self.sdk

    def store(self, settings):
        return store_for(settings, self.token, sdk=self.factory)


@pytest.fixture
def bitwarden(settings, tmp_path):
    return MadeUpBitwarden(settings, tmp_path)
