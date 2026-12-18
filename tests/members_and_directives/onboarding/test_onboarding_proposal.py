"""An onboarding proposed, built from what the readiness checks found (D-174): its content names
each feature by `ReadyFor`'s value and each missing item with its feature and who adds it, and its
fingerprint is the same each time it's built."""

import json

from sds.checks.result import Answer
from sds.members_and_directives.onboarding_proposal import (
    content_of,
    encoding_of,
    fingerprint_of_content,
    proposed_of,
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
