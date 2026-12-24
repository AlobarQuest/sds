"""An onboarding proposed and the client's answer to it, as entries the member's record keeps
(D-174): each comes back from its row whole, and the proposal's fingerprint is of its content."""

import json
from dataclasses import replace

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.members_and_directives.onboarding_proposal import fingerprint_of_content
from sds.members_and_directives.readiness import AddedBy, Missing, ReadyFor, Unread
from sds.record.member_entries import MemberName
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.rows import MEMBER_ROWS
from sds.record.samples import (
    onboarded,
    onboarding_approved,
    onboarding_correction,
    onboarding_proposed,
)

MEMBER = MemberName(client="client-a", name="app-a")


@pytest.mark.parametrize(
    "entry", onboarding_approved(MEMBER), ids=lambda entry: type(entry).__name__
)
def test_each_comes_back_from_its_row(entry):
    row = MEMBER_ROWS.row_of(entry)
    kept = MEMBER_ROWS.entry_of(row | {"number": 1, "body": json.loads(json.dumps(row["body"]))})
    assert kept == entry


def test_the_proposals_fingerprint_is_of_its_stored_content_and_names_it():
    proposed = onboarding_proposed(MEMBER)
    assert proposed.fingerprint == fingerprint_of_content(_body(proposed))
    assert proposed.name == proposed.fingerprint.sha256


def test_the_same_proposal_made_again_has_the_same_fingerprint():
    assert onboarding_proposed(MEMBER).fingerprint == onboarding_proposed(MEMBER).fingerprint


@pytest.mark.parametrize(
    "changed",
    [
        {"npm": False, "commands": ()},
        {"missing": ()},
        {"readiness": tuple(reversed(onboarding_proposed(MEMBER).readiness))},
    ],
    ids=["its footprint", "what's missing", "its readiness's order"],
)
def test_a_proposal_that_differs_has_another_fingerprint(changed):
    proposed = onboarding_proposed(MEMBER)
    assert replace(proposed, **changed).fingerprint != proposed.fingerprint


def test_the_content_holds_the_footprint_the_onboarding_entry_holds():
    assert onboarding_proposed(MEMBER).footprint() == onboarded(MEMBER).footprint()


@pytest.mark.parametrize(
    "changed",
    [
        {"readiness": ((ReadyFor.UPDATE, CheckAnswer.PASSED),) * 2},
        {
            "missing": ((ReadyFor.BACKUPS, Missing("a database's name", AddedBy.ONBOARDING)),),
            "readiness": (),
        },
        {"readiness": (("Update", CheckAnswer.PASSED),)},
        {"owner": "not a GitHub owner!"},
    ],
    ids=[
        "a feature's readiness twice",
        "a missing feature with no readiness",
        "a feature that isn't one",
        "a footprint",
    ],
)
def test_a_proposal_that_isnt_whole_is_refused_as_its_made(changed):
    with pytest.raises(ValueError):
        replace(onboarding_proposed(MEMBER), **changed)


def test_a_proposal_with_all_its_parts_comes_back_from_its_row():
    proposed = onboarding_correction(MEMBER)
    row = MEMBER_ROWS.row_of(proposed)
    assert MEMBER_ROWS.entry_of(row | {"number": 1, "body": _body(proposed)}) == proposed


@pytest.mark.parametrize(
    "changed",
    [
        {"databases": ()},
        {"deploys": None},
        {"unread": ((ReadyFor.MIGRATIONS, Unread("a file", "GitHub answered 502")),)},
        {"replaces": "0" * 64},
    ],
    ids=[
        "a database the footprint doesn't name",
        "an app for one that doesn't deploy",
        "a feature with no readiness",
        "a fingerprint that isn't one",
    ],
)
def test_a_proposals_parts_that_dont_fit_it_are_refused(changed):
    with pytest.raises(ValueError):
        replace(onboarding_correction(MEMBER), **changed)


def test_a_proposal_written_before_these_parts_were_reads_and_keeps_its_fingerprint():
    """The body and the name are as the release before wrote them."""
    name = "014d06ac7f5ee19b4fde678690369cd95ad66dea6339ed43a20ab190c83d3969"
    body = {
        "footprint": {
            "owner": "example-owner",
            "repository": "example-app",
            "resource": "repository-resource-1",
            "npm": True,
            "commands": ["test", "build"],
            "databases": [],
            "deploys": {
                "app": "app-resource-1",
                "running_commit_host": "app.example.test",
                "running_commit_path": "/commit",
                "health_host": "app.example.test",
                "health_path": "/health",
            },
            "migrations": None,
        },
        "missing": [
            {
                "feature": "Deploy",
                "missing": "a health address",
                "added_by": "added outside SDS",
            }
        ],
        "readiness": [
            {"feature": "Update", "answer": "passed"},
            {"feature": "Deploy", "answer": "failed"},
            {"feature": "Backups", "answer": "couldn't check"},
        ],
    }
    row = MEMBER_ROWS.row_of(onboarding_proposed(MEMBER))
    kept = MEMBER_ROWS.entry_of(row | {"number": 1, "name": name, "body": body})
    assert type(kept) is OnboardingProposed
    assert (kept.creates, kept.unread, kept.replaces) == (None, None, None)
    assert (kept.name, _body(kept)) == (name, body)


def _body(entry):
    """The row's body, as the record keeps it."""
    return json.loads(json.dumps(MEMBER_ROWS.row_of(entry)["body"]))
