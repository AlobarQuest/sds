"""The onboarding command, given the landlord's list of an app that already runs: what it proposes,
when a list is a new proposal, and which databases are ready for Backups."""

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.members_and_directives.onboard import CREATED_BEFORE, Step
from sds.members_and_directives.readiness import ReadyFor
from sds.members_and_directives.readiness_checks import DOCKERFILE_ITEM
from sds.modules.github.answers import GitHubAnswer, Read
from sds.orchestrator.entries import Answer
from sds.record.onboarding_in_force import (
    came_in_force,
    correction_in_force,
    features_once_created,
    in_force,
)
from tests.members_and_directives.onboarding.conftest import (
    ANOTHER_DATABASE,
    CHANGE_MANAGER,
    DATABASE,
    MEMBER,
    NOW,
    WARDEN,
    answer,
)
from tests.members_and_directives.onboarding.take_over.conftest import (
    ANOTHER_ID,
    DATABASE_ID,
    TAKES_OVER,
    TAKES_TWO,
    kept_list,
    proof,
    text_of,
)


def test_the_proposal_holds_the_list_and_creates_nothing(run, record, landlord, kept):
    assert run(TAKES_OVER, kept=text_of(kept)).step is Step.PROPOSED
    [proposed] = record.kept
    assert proposed.take_over.app.name == "Example shop"
    assert (proposed.creates.app, proposed.creates.databases) == (None, ())
    assert [ask.resource for _, ask in landlord.asked] == [CHANGE_MANAGER]


def test_the_same_list_again_adds_nothing_whenever_it_was_made(run, record, kept):
    run(TAKES_OVER, kept=text_of(kept))
    kept["time"] = "2026-12-19T09:00:00+00:00"
    assert run(TAKES_OVER, kept=text_of(kept)).step is Step.AWAITING
    assert len(record.kept) == 1


@pytest.mark.parametrize("changed", ["list", "proof"])
@pytest.mark.parametrize("answered", [None, Answer.APPROVE, Answer.REFUSE])
def test_a_changed_list_or_proof_is_a_new_proposal(run, record, kept, changed, answered):
    run(TAKES_OVER, kept=text_of(kept))
    if answered is not None:
        answer(record, answered)
    if changed == "list":
        # The networks aren't in the part, and the list's fingerprint covers them.
        kept["list"]["networks"]["joined"].append("another")
    else:
        kept["proofs"] = [proof(DATABASE_ID, "failed", "a has 1 rows, not 2")]
    assert run(TAKES_OVER, kept=text_of(kept)).step is Step.PROPOSED
    assert run(TAKES_OVER, kept=text_of(kept)).step is Step.AWAITING
    answer(record)


def test_which_id_each_name_is_is_part_of_what_the_client_approves(run, record):
    kept = text_of(kept_list([DATABASE_ID, ANOTHER_ID]))
    run(TAKES_TWO, kept=kept)
    swapped = (
        TAKES_TWO.replace(DATABASE_ID, "x").replace(ANOTHER_ID, DATABASE_ID).replace('"x"', "'y'")
    ).replace("'y'", f'"{ANOTHER_ID}"')
    assert run(swapped, kept=kept).step is Step.PROPOSED
    ids = [[each.uuid for each in entry.take_over.databases] for entry in record.kept]
    assert ids == [[DATABASE_ID, ANOTHER_ID], [ANOTHER_ID, DATABASE_ID]]


def test_a_list_with_a_part_that_couldnt_be_read_is_proposed(run, record, kept):
    listed = kept["list"]
    listed["settings"] = {"couldnt_check": "the hosting answered 502"}
    del listed["other_database_hosts"], listed["settings_whose_host_couldnt_be_checked"]
    assert run(TAKES_OVER, kept=text_of(kept)).step is Step.PROPOSED
    assert record.kept[-1].take_over.settings.reason == "the hosting answered 502"


def test_a_member_in_service_can_be_proposed_a_takeover_that_changes_nothing_else(
    run, record, kept
):
    """The onboarding in force names the app and database that already run."""
    without = TAKES_OVER.split("[takes_over]")[0]
    run(without)
    answer(record)
    assert run(without).step is Step.ONBOARDED
    before = in_force(record.entries(MEMBER))
    assert run(TAKES_OVER, kept=text_of(kept)).step is Step.PROPOSED
    assert in_force(record.entries(MEMBER)) == before


def test_what_onboarding_created_is_never_taken_over(run, onboarded, record, landlord, kept):
    added = len(record.kept)
    outcome = run(TAKES_OVER, kept=text_of(kept))
    assert (outcome.step, outcome.reason) == (Step.REFUSED, CREATED_BEFORE)
    assert (landlord.asked, len(record.kept)) == ([], added)


@pytest.mark.parametrize(
    ("answers", "on", "not_ready"),
    [
        (("passed", "passed"), True, ()),
        (("passed", "failed"), True, (ANOTHER_DATABASE,)),
        (("couldn't check", "passed"), True, (DATABASE,)),
        (("failed", "couldn't check"), False, (DATABASE, ANOTHER_DATABASE)),
    ],
)
def test_a_database_is_ready_for_backups_when_its_backup_passed(
    run, record, answers, on, not_ready
):
    kept = kept_list([DATABASE_ID, ANOTHER_ID])
    kept["proofs"] = [
        proof(uuid, given, "" if given == "passed" else "a made-up reason")
        for uuid, given in zip((DATABASE_ID, ANOTHER_ID), answers, strict=True)
    ]
    assert run(TAKES_TWO, kept=text_of(kept)).step is Step.PROPOSED
    [proposed] = record.kept
    assert (ReadyFor.BACKUPS in features_once_created(proposed)) is on
    [once_moved] = came_in_force([proposed, correction_in_force(proposed, WARDEN, NOW)])
    assert once_moved.databases_not_ready == not_ready
    unread = [each for each, _ in proposed.unread if each is ReadyFor.BACKUPS]
    assert len(unread) == answers.count("couldn't check")
    worst = next(each for each in ("failed", "couldn't check", "passed") if each in answers)
    assert dict(proposed.readiness)[ReadyFor.BACKUPS] is CheckAnswer(worst)


def test_an_app_taken_over_has_deploy_and_migrations_judged_by_their_own_checks(
    run, runs, record, repository, kept
):
    migrations = f'[migrations]\ncommand = "migrate"\npath = "db"\ndatabases = ["{DATABASE}"]\n\n'
    text = TAKES_OVER.replace("[creates]", f"{migrations}[creates]")
    run(text, kept=text_of(kept))
    assert features_once_created(record.kept[-1]) == tuple(ReadyFor)
    repository.files["Dockerfile"] = GitHubAnswer("Dockerfile", Read.NOT_THERE)
    kept["list"]["domains"] = []
    run(text, kept=text_of(kept))
    assert features_once_created(record.kept[-1]) == (ReadyFor.UPDATE, ReadyFor.BACKUPS)
    [(feature, item)] = record.kept[-1].missing
    assert (feature, item.what) == (ReadyFor.DEPLOY, DOCKERFILE_ITEM)


def test_an_app_thats_there_and_isnt_taken_over_keeps_deploy_off(run, runs, record):
    run(TAKES_OVER.split("[takes_over]")[0])
    assert features_once_created(record.kept[-1]) == (ReadyFor.UPDATE,)
