"""A client with one npm member, made-up locked versions, and a made-up registry. Nothing here
reaches GitHub or the registry."""

from datetime import UTC, datetime, timedelta

import pytest

from sds.intake.npm_updates import NpmReporter
from sds.members_and_directives.feature_in_force import FeatureInForce, FeatureIs
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.modules.github.installed import Installed, LockedDependency
from sds.modules.npm_registry.advisories import NO_ADVISORY
from sds.modules.npm_registry.reader import Latest, LatestAnswer
from sds.modules.toolchain.npm import MembersDependencies
from sds.orchestrator.stop import Switch
from sds.record.member_entries import MemberName
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
EVERY = timedelta(hours=6)
CLIENT = Client(name="client-a", identification="a passkey")
MEMBER = Member(name="member-a", client=CLIENT)
NAMED = MemberName.of(MEMBER)


class MadeUpDependencies:
    """The npm members, and what each one's lock file installs: `locked` holds the direct
    dependencies' versions, `nested` the names and versions of the others, and `others` what else
    the lock file's read tells. `refused` holds why Make can't update a dependency. An exception in
    `raises` is raised in place of them all. `is_update` says whether Update is on, and `read` keeps
    each member whose lock file was read."""

    def __init__(self):
        self.members = [NAMED]
        self.locked = {"left-pad": "1.3.0"}
        self.nested = []
        self.others = {}
        self.refused = {}
        self.raises = None
        self.is_update = FeatureInForce(FeatureIs.ON)
        self.read = []

    def update(self, member):
        return self.is_update

    def npm_members(self):
        return tuple(self.members)

    def installed(self, member):
        self.read.append(member)
        if self.raises is not None:
            raise self.raises
        direct = dict(self.locked)
        locked = {LockedDependency(*each) for each in (*direct.items(), *self.nested)}
        found = Installed(direct=direct, locked=frozenset(locked), **self.others)
        return MembersDependencies(found, self.refused)


class MadeUpRegistry:
    """Gives each dependency's latest version from `versions`; couldn't check for one not there.
    Gives each dependency's known vulnerability from `vulnerabilities`, by its name; none for one
    not there. Gives each one's fix from `fixes`; none published for one not there, and an exception
    there is raised."""

    def __init__(self):
        self.versions = {"left-pad": "1.3.0"}
        self.vulnerabilities = {}
        self.fixes = {}
        self.asked = []
        self.asked_about = []

    def advisories(self, batch):
        self.asked_about += batch.dependencies
        return {
            each: self.vulnerabilities.get(each.name, NO_ADVISORY) for each in batch.dependencies
        }

    def fix(self, name, installed, vulnerable):
        fixed = self.fixes.get(name)
        if isinstance(fixed, Exception):
            raise fixed
        return fixed

    def latest(self, name):
        self.asked.append(name)
        if name not in self.versions:
            return LatestAnswer(Latest.COULDNT_CHECK, reason="the registry answered 500")
        return LatestAnswer(Latest.THE_VERSION, self.versions[name])


class Clear:
    """The Warden's stop, clear."""

    def ask(self, stage):
        return Switch.CLEAR


@pytest.fixture
def dependencies():
    return MadeUpDependencies()


@pytest.fixture
def registry():
    return MadeUpRegistry()


@pytest.fixture
def member_record():
    return InMemoryMemberRecord()


@pytest.fixture
def works():
    return InMemoryRecord()


@pytest.fixture
def reporter(dependencies, registry, member_record, works):
    return NpmReporter(
        dependencies=dependencies,
        registry=registry,
        record=member_record,
        works=works,
        members=lambda: Portfolio(CLIENT, [MEMBER]),
        stop=Clear(),
        every=EVERY,
    )
