"""The instance's outside parts read the client's members, and each one's parts, from its record:
onboarding's entry and the client's entries. A record that can't be read is couldn't check from
every reader, never none."""

import secrets
import time
from contextlib import ExitStack
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets.outbound import Outbound
from sds.instance.member_stations import MemberRepository
from sds.instance.outside import outside_parts
from sds.instance.outside_settings import (
    CLIENT_NAME,
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_PASSWORD_SECRET,
    RECORD_PORT,
    RECORD_ROLE,
)
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.members_and_directives.on_the_record import MemberUnreadError
from sds.members_and_directives.people import Client, Member
from sds.modules.bitwarden.settings import ORGANIZATION, SDS_PROJECT
from sds.modules.github.repository import Repository
from sds.record.member_entries import MemberName
from sds.record.member_parts import DirectiveSet, VersionLimitSet
from sds.record.samples import CLIENT, NOON, approval_of, onboarded
from tests.fakes.bitwarden.conftest import FakeSdk, a_token, secret
from tests.record.conftest import started_record

CLIENT_A = "client-a"
MEMBER = MemberName(client=CLIENT_A, name="app-a")
DATABASE = "database-resource-1"


class NoTokens:
    """Where a GitHub token is asked for, which no test here reaches."""

    def github_token(self, resource, expected, now):
        raise AssertionError("a GitHub token was asked for")


def never_sent(method, url, headers, body, timeout, largest_body=None):
    raise AssertionError("a request was sent")


def now():
    return datetime.now(UTC)


@pytest.fixture
def outside_over(read, tmp_path):
    """The outside parts, built as the instance's start builds them, over the record `at` names,
    with the record role's password in the fake Bitwarden, or none there when `password` is
    None."""

    def build(at=None, password=None):
        changes = {CLIENT_NAME.name: f'"{CLIENT_A}"'}
        if at is not None:
            address, database, role = at
            changes |= {
                RECORD_HOST.name: f'"{address.host}"',
                RECORD_PORT.name: str(address.port or 5432),
                RECORD_DATABASE.name: f'"{database}"',
                RECORD_ROLE.name: f'"{role}"',
            }
        settings = read(**changes)
        sdk = FakeSdk()
        if password is not None:
            secret_id = settings.value_of(RECORD_PASSWORD_SECRET)
            organization, project = settings.value_of(ORGANIZATION), settings.value_of(SDS_PROJECT)
            sdk.replies[secret_id] = secret(secret_id, organization, project, password)
        token_file = tmp_path / "bitwarden-token"
        token_file.write_text(a_token().reveal())
        token_file.chmod(0o400)
        return outside_parts(
            settings,
            token_file=token_file,
            sdk=lambda api, identity: sdk,
            outbound=Outbound(never_sent, sleep=time.sleep),
            stop_file=tmp_path / "wardens-stop",
            landlord_credential_file=tmp_path / "landlord-credential",
        )

    return build


@pytest.fixture
def on_the_record(outside_over):
    """The outside parts over a record of their own, which holds onboarding's entry for `MEMBER`,
    naming one database, with one directive and one version limit the client set."""
    with ExitStack() as stack:
        password = secrets.token_urlsafe(16)
        outside = outside_over(started_record(stack, password), password)
        onboarding = replace(onboarded(MEMBER), databases=(DATABASE,))
        for entry in (
            *approval_of(onboarding),
            onboarding,
            DirectiveSet(member=MEMBER, kind=WITHIN_ITS_MAJOR_VERSION.name, by=CLIENT, at=NOON),
            VersionLimitSet(
                member=MEMBER, dependency="left-pad", below="2.0.0", by=CLIENT, at=NOON
            ),
        ):
            outside.member_record.add(entry)
        yield outside
        outside.engine.dispose()


def test_the_members_and_each_ones_parts_are_read_from_the_record(on_the_record):
    outside = on_the_record
    portfolio = outside.members()
    assert {member.name for member in portfolio.members} == {MEMBER.name}

    member, known = outside.whats_known.read(CLIENT_A, MEMBER.name)
    assert member == Member(MEMBER.name, Client(CLIENT_A, member.client.identification))
    assert [directive.kind for directive in known.directives] == [WITHIN_ITS_MAJOR_VERSION]
    _, limits = outside.version_limits.limits(MEMBER)
    assert [(limit.dependency, limit.below) for limit in limits] == [("left-pad", "2.0.0")]
    assert outside.release_parts.release_part(MEMBER)[1].app == "app-resource-1"
    assert outside.make_parts.make_part(MEMBER)[1].repository == "repository-resource-1"
    assert outside.databases.databases(MEMBER)[1].names == (DATABASE,)
    assert outside.repositories.repository_of(MEMBER) == MemberRepository(
        Repository("example-owner", "example-app"), "repository-resource-1"
    )
    assert outside.npm(NoTokens(), now).npm_members() == (MEMBER,)


@pytest.fixture
def unreadable(outside_over):
    """The outside parts over a record whose password the store doesn't hold, so no read of it
    can connect."""
    outside = outside_over()
    yield outside
    outside.engine.dispose()


def test_the_members_and_whats_known_are_unread_when_the_record_cant_be_read(unreadable):
    assert type(unreadable.members()) is Unread
    assert type(unreadable.whats_known.read(CLIENT_A, MEMBER.name)) is Unread


@pytest.mark.parametrize(
    "reading",
    [
        lambda outside: outside.version_limits.limits(MEMBER),
        lambda outside: outside.release_parts.release_part(MEMBER),
        lambda outside: outside.make_parts.make_part(MEMBER),
        lambda outside: outside.databases.databases(MEMBER),
        lambda outside: outside.repositories.repository_of(MEMBER),
        lambda outside: outside.npm(NoTokens(), now).npm_members(),
        lambda outside: outside.npm(NoTokens(), now).installed(MEMBER),
    ],
    ids=[
        "version limits",
        "Release part",
        "Make part",
        "databases",
        "repository",
        "npm members",
        "installed dependencies",
    ],
)
def test_each_part_is_couldnt_check_when_the_record_cant_be_read(unreadable, reading):
    with pytest.raises(MemberUnreadError):
        reading(unreadable)
