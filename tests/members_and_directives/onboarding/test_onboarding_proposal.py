"""An onboarding proposed, built from what the readiness checks found (D-174): its content names
each feature by `ReadyFor`'s value and each missing item with its feature and who adds it, and its
fingerprint is the same each time it's built."""

import json
from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.onboarding_proposal import (
    AppToCreate,
    DatabaseToCreate,
    ToCreate,
    content_of,
    creates_content,
    encoding_of,
    fingerprint_of_content,
    proposed_of,
    unread_content,
)
from sds.members_and_directives.readiness import (
    AddedBy,
    FeatureReadiness,
    Missing,
    Readiness,
    ReadyFor,
    Unread,
)

FOOTPRINT = {
    "owner": "owner-a",
    "repository": "app-a",
    "resource": "resource-a",
    "npm": True,
    "commands": ["npm test"],
    "databases": [],
    "deploys": None,
    "migrations": None,
}
READINESS = Readiness(
    (
        FeatureReadiness(ReadyFor.UPDATE, Answer.PASSED),
        FeatureReadiness(
            ReadyFor.BACKUPS,
            Answer.COULDNT_CHECK,
            missing=(Missing("the database db-a", AddedBy.ONBOARDING),),
            unread=(Unread("the landlord's list", "the landlord didn't answer"),),
        ),
    )
)


CREATES = ToCreate(
    app=AppToCreate(branch="main", port=3000, cpu_millicores=500, memory_mib=256),
    databases=(DatabaseToCreate(name="db-a", cpu_millicores=250, memory_mib=512),),
)


def _content():
    return content_of(FOOTPRINT, *proposed_of(READINESS))


def test_a_proposal_built_from_readiness_has_the_same_fingerprint_each_time():
    assert fingerprint_of_content(_content()) == fingerprint_of_content(_content())


def test_its_content_names_each_feature_and_each_missing_items_feature_and_who_adds_it():
    content = json.loads(encoding_of(_content()))
    assert content["missing"] == [
        {"feature": "Backups", "missing": "the database db-a", "added_by": "onboarding creates it"}
    ]
    assert content["readiness"] == [
        {"feature": "Update", "answer": Answer.PASSED.value},
        {"feature": "Backups", "answer": Answer.COULDNT_CHECK.value},
    ]


def _with_creates(creates=CREATES):
    return _content() | {"creates": creates_content(creates)}


@pytest.mark.parametrize(
    "changed",
    [
        {"branch": "next"},
        {"port": 3001},
        {"cpu_millicores": 501},
        {"memory_mib": 257},
    ],
    ids=lambda changed: next(iter(changed)),
)
def test_the_fingerprint_covers_the_branch_port_and_limits_of_the_app_created(changed):
    assert CREATES.app is not None
    other = replace(CREATES, app=replace(CREATES.app, **changed))
    assert fingerprint_of_content(_with_creates(other)) != fingerprint_of_content(_with_creates())


@pytest.mark.parametrize("changed", [{"cpu_millicores": 251}, {"memory_mib": 513}], ids=str)
def test_the_fingerprint_covers_the_limits_of_each_database_created(changed):
    other = replace(CREATES, databases=(replace(CREATES.databases[0], **changed),))
    assert fingerprint_of_content(_with_creates(other)) != fingerprint_of_content(_with_creates())


def test_the_fingerprint_covers_why_an_item_couldnt_be_read_and_the_onboarding_replaced():
    unread = unread_content((ReadyFor.BACKUPS, Unread("the list", "GitHub answered 502", 502)))
    prints = {
        fingerprint_of_content(_content() | more)
        for more in (
            {},
            {"unread": [unread]},
            {"unread": [unread | {"reason": "another"}]},
            {"replaces": "0" * 64},
            {"replaces": "1" * 64},
        )
    }
    assert len(prints) == 5


@pytest.mark.parametrize(
    "more",
    [
        {"creates": {"app": None}},
        {"creates": {"app": {"branch": "main"}, "databases": []}},
        {"creates": {"app": None, "databases": [{"name": "db-a"}]}},
        {"unread": [{"feature": "Backups", "unread": "the list"}]},
        {"made-up-part": 1},
    ],
    ids=str,
)
def test_content_without_exactly_its_parts_is_refused(more):
    with pytest.raises(ValueError):
        encoding_of(_content() | more)
