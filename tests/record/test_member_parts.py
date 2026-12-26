"""The entries that hold a member's parts: each is checked as it's made, comes back from its row as
it was added, and gives out the part it holds."""

from dataclasses import replace

import pytest

from sds.members_and_directives.footprint import Databases, Deploys, DoesntDeploy, Migrations
from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.members_and_directives.people import Client, Member
from sds.members_and_directives.readiness import ReadyFor
from sds.modules.github.repository import Repository
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.errors import UnreadableEntryError
from sds.record.member_entries import MemberName
from sds.record.member_parts import (
    ONBOARDING,
    DirectiveChanged,
    DirectiveSet,
    HouseRuleSwitched,
    HowOnboarded,
    Onboarded,
    VersionLimitChanged,
    VersionLimitSet,
)
from sds.record.rows import MEMBER_ROWS, is_same_entry
from sds.record.samples import CLIENT, NOON, WARDEN, onboarded

MEMBER = MemberName(client="client-1", name="app-1")
MIGRATIONS = Migrations("migrate", "db/migrations", ("db-resource-1",))
OF = Member("app-1", Client("client-1", "a passkey"))


def test_onboarding_gives_out_its_footprint_and_repository():
    entry = onboarded(MEMBER)
    assert entry.name == ONBOARDING
    assert entry.github() == Repository("example-owner", "example-app")
    release = entry.release_part(OF)
    assert type(release) is Deploys
    assert (release.member, release.app, release.health_path) == (OF, "app-resource-1", "/health")
    make = entry.make_part(OF)
    assert (make.member, make.repository, make.commands) == (
        OF,
        "repository-resource-1",
        ("test", "build"),
    )


def test_onboarding_gives_out_its_databases_none_by_default():
    assert onboarded(MEMBER).databases_part(OF) == Databases(OF)
    entry = replace(onboarded(MEMBER), databases=("db-resource-1",))
    assert entry.databases_part(OF).names == ("db-resource-1",)


def test_onboarding_gives_its_migrations_to_the_make_part_none_by_default():
    assert onboarded(MEMBER).make_part(OF).migrations is None
    entry = replace(onboarded(MEMBER), databases=("db-resource-1",), migrations=MIGRATIONS)
    assert entry.make_part(OF).migrations == MIGRATIONS


@pytest.mark.parametrize(
    "wrong",
    [
        {"migrations": MIGRATIONS},
        {"databases": ("db-resource-1",), "migrations": MIGRATIONS, "deploys": None},
        {"databases": ("db-resource-2",), "migrations": MIGRATIONS},
        {"databases": ("db-resource-1",), "migrations": ("migrate", "db/migrations")},
    ],
    ids=["a database not its own", "an app that doesn't deploy", "another database", "a tuple"],
)
def test_onboarding_refuses_migrations_not_for_its_app_and_databases(wrong):
    with pytest.raises(ValueError):
        replace(onboarded(MEMBER), **wrong)


def test_an_app_with_nowhere_to_be_found_doesnt_deploy():
    assert replace(onboarded(MEMBER), deploys=None).release_part(OF) == DoesntDeploy(OF)


@pytest.mark.parametrize(
    "wrong",
    [
        {"owner": "not an owner"},
        {"repository": ".."},
        {"resource": " "},
        {"npm": "yes"},
        {"commands": ["test"]},
        {"commands": ("deploy",)},
        {"databases": ["db-resource-1"]},
        {"databases": ("not a name",)},
        {"databases": ("db-resource-1", "db-resource-1")},
        {"how": "by hand"},
        {"deploys": {"app": "a"}},
        {"by": CLIENT},
        {"by": Actor(ActorKind.MODULE, "module-1")},
    ],
    ids=str,
)
def test_onboarding_refuses_a_footprint_that_fails_its_checks(wrong):
    with pytest.raises(ValueError):
        replace(onboarded(MEMBER), **wrong)


@pytest.mark.parametrize("field", ["app", "running_commit_host", "health_path"])
def test_onboarding_refuses_an_app_at_another_shape(field):
    entry = onboarded(MEMBER)
    assert entry.deploys is not None
    with pytest.raises(ValueError):
        replace(entry, deploys=replace(entry.deploys, **{field: "not a name or a host"}))


def test_a_directive_is_for_a_declared_kind():
    entry = DirectiveSet(member=MEMBER, kind=WITHIN_ITS_MAJOR_VERSION.name, by=CLIENT, at=NOON)
    assert entry.name == WITHIN_ITS_MAJOR_VERSION.name
    assert entry.directive(OF).kind == WITHIN_ITS_MAJOR_VERSION
    with pytest.raises(ValueError):
        replace(entry, kind="a kind nobody declared")


def test_a_version_limit_is_below_a_release_version():
    entry = VersionLimitSet(member=MEMBER, dependency="left-pad", below="2.0.0", by=CLIENT, at=NOON)
    assert entry.name == "left-pad"
    limit = entry.limit(OF)
    assert (limit.member, limit.dependency, limit.below) == (OF, "left-pad", "2.0.0")
    for wrong in ({"below": "2.x"}, {"dependency": " "}, {"by": WARDEN}):
        with pytest.raises(ValueError):
            replace(entry, **wrong)


DIRECTIVE = DirectiveChanged(
    member=MEMBER, kind=WITHIN_ITS_MAJOR_VERSION.name, number=2, on=True, by=CLIENT, at=NOON
)
LIMIT = VersionLimitChanged(
    member=MEMBER, dependency="left-pad", number=2, below="2.0.0", by=CLIENT, at=NOON
)
SWITCH = HouseRuleSwitched(
    member=MEMBER, rule=4, number=2, on=False, reason="down by design", by=WARDEN, at=NOON
)


@pytest.mark.parametrize(
    ("entry", "wrong"),
    [
        (DIRECTIVE, {"kind": "a kind nobody declared"}),
        (DIRECTIVE, {"on": 1}),
        (DIRECTIVE, {"number": 0}),
        (DIRECTIVE, {"number": True}),
        (LIMIT, {"below": "2.x"}),
        (LIMIT, {"dependency": " ", "below": None}),
        (SWITCH, {"on": "off"}),
        (SWITCH, {"reason": " "}),
    ],
    ids=str,
)
def test_a_change_refuses_what_fails_its_checks(entry, wrong):
    with pytest.raises(ValueError):
        replace(entry, **wrong)


@pytest.mark.parametrize(
    "entry",
    [
        DIRECTIVE,
        LIMIT,
        SWITCH,
        replace(LIMIT, below=None),
        replace(LIMIT, dependency="a, change 1"),
    ],
    ids=lambda entry: entry.name,
)
def test_a_change_comes_back_from_its_row(entry):
    row = MEMBER_ROWS.row_of(entry)
    assert is_same_entry(MEMBER_ROWS.entry_of(row | {"number": 1}), entry)


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": "left-pad"},
        {"name": "left-pad, change 02"},
        {"name": "left-pad, change two"},
        {"body": {}},
        {"body": {"below": None, "color": "red"}},
    ],
    ids=str,
)
def test_a_changes_row_that_isnt_whole_cant_be_read(wrong):
    row = MEMBER_ROWS.row_of(LIMIT) | {"number": 1} | wrong
    with pytest.raises(UnreadableEntryError):
        MEMBER_ROWS.entry_of(row)


@pytest.mark.parametrize("deploys", ["deploys", None])
def test_onboarding_comes_back_from_its_row(deploys):
    entry = onboarded(MEMBER) if deploys else replace(onboarded(MEMBER), deploys=None)
    entry = replace(entry, databases=("db-resource-1", "db-resource-2"))
    row = MEMBER_ROWS.row_of(entry)
    assert is_same_entry(MEMBER_ROWS.entry_of(row | {"number": 1}), entry)


def test_onboarding_with_migrations_comes_back_from_its_row():
    entry = replace(onboarded(MEMBER), databases=("db-resource-1",), migrations=MIGRATIONS)
    row = MEMBER_ROWS.row_of(entry)
    assert is_same_entry(MEMBER_ROWS.entry_of(row | {"number": 1}), entry)


def test_an_onboarding_row_with_no_migrations_holds_no_migrations_key():
    """So the reader before migrations, which refuses a key it doesn't know, still reads it."""
    body = MEMBER_ROWS.row_of(onboarded(MEMBER))["body"]
    assert isinstance(body, dict) and "migrations" not in body


def test_onboarding_by_the_command_comes_back_with_the_features_on():
    entry = replace(onboarded(MEMBER), features=(ReadyFor.UPDATE, ReadyFor.BACKUPS))
    row = MEMBER_ROWS.row_of(entry)
    body = row["body"]
    assert isinstance(body, dict) and body["features"] == ["Update", "Backups"]
    assert is_same_entry(MEMBER_ROWS.entry_of(row | {"number": 1}), entry)


def test_an_onboarding_row_done_by_hand_holds_no_features_and_reads_as_none_on():
    """So the reader before the command, which refuses a key it doesn't know, still reads it."""
    entry = replace(onboarded(MEMBER), how=HowOnboarded.BY_HAND, features=())
    row = MEMBER_ROWS.row_of(entry)
    assert isinstance(row["body"], dict) and "features" not in row["body"]
    kept = MEMBER_ROWS.entry_of(row | {"number": 1})
    assert isinstance(kept, Onboarded) and kept.features == ()


@pytest.mark.parametrize(
    "features",
    [
        (ReadyFor.UPDATE, ReadyFor.UPDATE),
        (ReadyFor.BACKUPS, ReadyFor.UPDATE),
        ("Update",),
        [ReadyFor.UPDATE],
    ],
    ids=str,
)
def test_onboarding_names_each_feature_on_once_in_their_order(features):
    with pytest.raises(ValueError, match="feature"):
        replace(onboarded(MEMBER), features=features)


def test_onboarding_done_by_hand_names_no_feature_on():
    with pytest.raises(ValueError, match="by hand"):
        replace(onboarded(MEMBER), how=HowOnboarded.BY_HAND)


def test_an_onboarding_row_kept_before_databases_reads_as_naming_none():
    row = MEMBER_ROWS.row_of(onboarded(MEMBER))
    kept = row["body"]
    assert isinstance(kept, dict)
    body = {key: value for key, value in kept.items() if key != "databases"}
    entry = MEMBER_ROWS.entry_of(row | {"number": 1, "body": body})
    assert isinstance(entry, Onboarded) and entry.databases == ()


@pytest.mark.parametrize(
    "body",
    [
        {"how": "by mail"},
        {"features": ["Flying"]},
        {"features": "Update"},
        {"npm": "true"},
        {"deploys": {"app": "app-resource-1"}},
        {"commands": "test"},
        {"databases": "db-resource-1"},
        {"migrations": {"command": "migrate"}},
        {"migrations": "migrate"},
        {"migrations": None},
        {"extra": 1},
    ],
    ids=str,
)
def test_an_onboarding_row_of_another_shape_is_unreadable(body):
    row = MEMBER_ROWS.row_of(onboarded(MEMBER))
    with pytest.raises(UnreadableEntryError):
        MEMBER_ROWS.entry_of(row | {"number": 1, "body": row["body"] | body})
