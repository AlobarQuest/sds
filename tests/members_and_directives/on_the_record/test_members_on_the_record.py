"""Each reader of a member's parts answers from the entries stored: a stored part, none stored, and
a record that can't be read, which is couldn't check and never "none"."""

from dataclasses import replace

import pytest

from sds.instance.member_stations import MemberRepository
from sds.members_and_directives.coverage import Known, Unread
from sds.members_and_directives.feature_in_force import FeatureInForce, FeatureIs
from sds.members_and_directives.footprint import Databases, Deploys, DoesntDeploy, MakePart
from sds.members_and_directives.kinds_of_change import HOUSE_RULE_KINDS, WITHIN_ITS_MAJOR_VERSION
from sds.members_and_directives.on_the_record import MembersOnTheRecord, MemberUnreadError
from sds.members_and_directives.people import Member, Portfolio
from sds.members_and_directives.readiness import (
    ADDRESSES_ITEM,
    AddedBy,
    Missing,
    ReadyFor,
    database_item,
    existing_item,
)
from sds.modules.github.repository import Repository
from sds.record.member_parts import DirectiveSet, HowOnboarded, VersionLimitSet
from sds.record.samples import CLIENT as A_PERSON_AT_THE_CLIENT
from sds.record.samples import NOON, approval_of, onboarded
from tests.members_and_directives.on_the_record.conftest import (
    CLIENT,
    MEMBER,
    UnreadableRecord,
    never_deployed,
)

APP_A = Member(MEMBER.name, CLIENT)
SECRET_TEXT = "made-up-row-text"


def a_directive(member=MEMBER):
    kind = WITHIN_ITS_MAJOR_VERSION.name
    return DirectiveSet(member=member, kind=kind, by=A_PERSON_AT_THE_CLIENT, at=NOON)


def a_limit(member=MEMBER, dependency="left-pad"):
    return VersionLimitSet(
        member=member, dependency=dependency, below="2.0.0", by=A_PERSON_AT_THE_CLIENT, at=NOON
    )


def unreadable(**lists):
    record = UnreadableRecord(**lists)
    return MembersOnTheRecord(record, record, CLIENT, never_deployed)


# The client's members


def test_the_members_are_those_onboarded(reads, onboard, a_fact):
    onboard()
    onboard("app-b")
    members = reads.members()
    assert type(members) is Portfolio
    assert members.members == {APP_A, Member("app-b", CLIENT)}


def test_no_member_onboarded_is_a_portfolio_with_none(reads, a_fact):
    members = reads.members()
    assert type(members) is Portfolio
    assert members.members == frozenset()


@pytest.mark.parametrize("lists", [True, False])
def test_members_that_cant_be_read_are_unread(lists):
    members = unreadable(lists=lists).members()
    assert type(members) is Unread
    assert SECRET_TEXT not in members.reason


# What's known of a member


def test_whats_known_holds_each_directive_and_the_house_rules(reads, record, onboard):
    onboard()
    record.add(a_directive())
    member, known = reads.read(CLIENT.name, MEMBER.name)
    assert member == APP_A
    assert [directive.kind for directive in known.directives] == [WITHIN_ITS_MAJOR_VERSION]
    assert all(directive.member == APP_A for directive in known.directives)
    assert (known.house_rule_kinds, known.turned_off) == (HOUSE_RULE_KINDS, ())


def test_no_directive_stored_is_known_as_none(reads, onboard):
    onboard()
    assert reads.read(CLIENT.name, MEMBER.name) == (
        APP_A,
        Known(directives=(), house_rule_kinds=HOUSE_RULE_KINDS, turned_off=()),
    )


@pytest.mark.parametrize(
    ("client", "member"),
    [(CLIENT.name, "app-never-onboarded"), ("client-b", MEMBER.name)],
)
def test_a_member_not_onboarded_or_another_clients_is_unread(reads, onboard, client, member):
    onboard()
    assert type(reads.read(client, member)) is Unread


def test_whats_known_that_cant_be_read_is_unread():
    known = unreadable().read(CLIENT.name, MEMBER.name)
    assert type(known) is Unread
    assert SECRET_TEXT not in known.reason


# Each part a reader raises for when it can't be read


def parts(reads):
    return {
        "limits": reads.limits,
        "release_part": reads.release_part,
        "make_part": reads.make_part,
        "repository_of": reads.repository_of,
        "databases": reads.databases,
    }


@pytest.mark.parametrize(
    "part", ["limits", "release_part", "make_part", "repository_of", "databases"]
)
def test_a_part_of_a_member_not_onboarded_raises(reads, a_fact, part):
    with pytest.raises(MemberUnreadError, match="no onboarding entry"):
        parts(reads)[part](a_fact)


@pytest.mark.parametrize(
    "part", ["limits", "release_part", "make_part", "repository_of", "databases"]
)
def test_a_part_of_another_clients_member_raises(reads, onboard, part):
    onboard()
    with pytest.raises(MemberUnreadError, match="another client's"):
        parts(reads)[part](replace(MEMBER, client="client-b"))


@pytest.mark.parametrize(
    "part", ["limits", "release_part", "make_part", "repository_of", "databases"]
)
def test_a_part_that_cant_be_read_raises_without_the_rows_text(part):
    with pytest.raises(MemberUnreadError) as raised:
        parts(unreadable())[part](MEMBER)
    assert SECRET_TEXT not in str(raised.value)


# Version limits


def test_each_version_limit_stored_is_read(reads, record, onboard):
    onboard()
    record.add(a_limit())
    record.add(a_limit(dependency="@types/node"))
    member, limits = reads.limits(MEMBER)
    assert member == APP_A
    assert [(limit.member, limit.dependency, limit.below) for limit in limits] == [
        (APP_A, "left-pad", "2.0.0"),
        (APP_A, "@types/node", "2.0.0"),
    ]


def test_no_version_limit_stored_is_none(reads, onboard):
    onboard()
    assert reads.limits(MEMBER) == (APP_A, ())


def test_another_members_limit_isnt_this_ones(reads, record, onboard):
    onboard()
    other = onboard("app-b")
    record.add(a_limit(member=other))
    assert reads.limits(MEMBER) == (APP_A, ())


# The footprint's parts and the repository


def test_the_release_part_is_onboardings(reads, onboard):
    onboard()
    member, part = reads.release_part(MEMBER)
    assert member == APP_A
    assert type(part) is Deploys
    assert (part.member, part.app) == (APP_A, "app-resource-1")


def test_an_app_onboarded_with_nowhere_to_deploy_doesnt_deploy(reads, onboard):
    onboard(deploys=None)
    assert reads.release_part(MEMBER) == (APP_A, DoesntDeploy(APP_A))


def test_the_make_part_is_onboardings(reads, onboard):
    onboard()
    assert reads.make_part(MEMBER) == (
        APP_A,
        MakePart(APP_A, "repository-resource-1", commands=("test", "build")),
    )


def test_the_databases_are_onboardings_and_none_by_default(reads, onboard):
    onboard()
    assert reads.databases(MEMBER) == (APP_A, Databases(APP_A))
    onboard("app-b", databases=("db-resource-1", "db-resource-2"))
    member = replace(MEMBER, name="app-b")
    assert reads.databases(member)[1].names == ("db-resource-1", "db-resource-2")


def test_the_repository_is_onboardings(reads, onboard):
    onboard()
    assert reads.repository_of(MEMBER) == MemberRepository(
        Repository("example-owner", "example-app"), "repository-resource-1"
    )


# The features in force


def test_a_feature_is_on_or_off_by_the_onboarding_in_force(reads, onboard):
    onboard()
    assert reads.feature(MEMBER, ReadyFor.UPDATE) == FeatureInForce(FeatureIs.ON)
    assert reads.feature(MEMBER, ReadyFor.DEPLOY) == FeatureInForce(FeatureIs.OFF)


def test_every_feature_is_on_for_a_member_onboarded_by_hand(reads, record):
    """It's from before there were proposals, so nobody was asked."""
    record.kept.append(replace(onboarded(MEMBER), how=HowOnboarded.BY_HAND, features=()))
    assert {reads.feature(MEMBER, each).answer for each in ReadyFor} == {FeatureIs.ON}
    _, part = reads.release_part(MEMBER)
    assert type(part) is Deploys and part.off == ()


def test_a_feature_that_cant_be_read_is_couldnt_check_never_off_without_the_rows_text(
    reads, a_fact
):
    unread = unreadable().feature(MEMBER, ReadyFor.UPDATE)
    assert unread.answer is FeatureIs.COULDNT_CHECK
    assert unread.reason and SECRET_TEXT not in unread.reason
    assert reads.feature(a_fact, ReadyFor.UPDATE).answer is FeatureIs.COULDNT_CHECK


def test_the_release_part_names_the_features_off(reads, onboard):
    onboard()
    _, part = reads.release_part(MEMBER)
    assert type(part) is Deploys
    assert part.off == (ReadyFor.DEPLOY, ReadyFor.BACKUPS, ReadyFor.MIGRATIONS)
    assert part.not_deployed_yet is False


def a_created_app(record):
    """`MEMBER` is onboarded with an app onboarding creates, whose addresses nothing answers at."""
    entry = onboarded(MEMBER)
    proposed, approval = approval_of(entry)
    addresses = Missing(ADDRESSES_ITEM, AddedBy.ONBOARDING)
    proposed = replace(proposed, missing=((ReadyFor.DEPLOY, addresses),))
    for each in (proposed, replace(approval, fingerprint=proposed.fingerprint), entry):
        record.add(each)


@pytest.mark.parametrize("deployed", [True, False])
def test_a_created_app_isnt_deployed_yet_until_release_deploys_it(record, deployed):
    a_created_app(record)
    asked = []
    reads = MembersOnTheRecord(record, record, CLIENT, lambda *app: asked.append(app) or deployed)
    _, part = reads.release_part(MEMBER)
    assert type(part) is Deploys and part.not_deployed_yet is not deployed
    assert asked == [(MEMBER, "app-resource-1")]


def test_works_that_cant_be_read_make_a_created_apps_release_part_unread(record):
    def raises(member, app):
        raise OSError(SECRET_TEXT)

    a_created_app(record)
    with pytest.raises(MemberUnreadError) as raised:
        MembersOnTheRecord(record, record, CLIENT, raises).release_part(MEMBER)
    assert SECRET_TEXT not in str(raised.value)


def test_the_databases_name_those_not_ready(reads, record):
    names = ("db-resource-1", "db-resource-2")
    entry = replace(onboarded(MEMBER), databases=names)
    proposed, _ = approval_of(entry)
    exists = Missing(existing_item(database_item(names[1])), AddedBy.OUTSIDE_SDS)
    proposed = replace(proposed, missing=((ReadyFor.BACKUPS, exists),))
    approval = replace(approval_of(entry)[1], fingerprint=proposed.fingerprint)
    for each in (proposed, approval, entry):
        record.add(each)
    _, databases = reads.databases(MEMBER)
    assert (databases.ready, databases.not_ready) == (names[:1], names[1:])


# The npm members


def test_the_npm_members_are_those_whose_footprint_names_npm(reads, onboard, a_fact):
    onboard()
    onboard("app-b", npm=False)
    assert reads.npm_members() == (MEMBER,)


def test_no_npm_member_is_none(reads, onboard):
    onboard(npm=False)
    assert reads.npm_members() == ()


@pytest.mark.parametrize("lists", [True, False])
def test_npm_members_that_cant_be_read_raise(lists):
    with pytest.raises(MemberUnreadError) as raised:
        unreadable(lists=lists).npm_members()
    assert SECRET_TEXT not in str(raised.value)
