"""Onboarding run again for a member whose app was taken over: the app and its databases are the
member's, whether the run is given the takeover's files or not, so its features stay on."""

import json
from dataclasses import replace

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.members_and_directives.onboard import TAKEN_BEFORE, Step
from sds.members_and_directives.readiness import AddedBy, Missing, ReadyFor, existing_item
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.record.onboarding_in_force import in_force
from tests.members_and_directives.onboarding.conftest import (
    ANOTHER_DATABASE,
    APP,
    DATABASE,
    FOOTPRINT,
    MEMBER,
    NO_CREATES,
    WITH_ANOTHER_DATABASE,
    answer,
)
from tests.members_and_directives.onboarding.take_over.conftest import (
    APP_ID,
    DATABASE_ID,
    KEPT,
    TAKES_OVER,
    kept_list,
    move_shown,
    proof,
    text_of,
)

FILES = [(TAKES_OVER, KEPT), (NO_CREATES, None), (FOOTPRINT, None)]
"""The takeover's own; the same without it; and one that names all of it in `[creates]`."""
ON = (ReadyFor.UPDATE, ReadyFor.DEPLOY, ReadyFor.BACKUPS)


def features(record):
    force = in_force(record.entries(MEMBER))
    assert force is not None
    return force.onboarded.features


@pytest.mark.parametrize(("text", "kept"), FILES)
def test_an_unchanged_run_proposes_nothing(run, taken, record, landlord, text, kept):
    added = list(record.kept)
    assert run(text, kept=kept).step is Step.ALREADY_ONBOARDED
    assert (landlord.asked, record.kept) == ([], added)


@pytest.mark.parametrize(("text", "kept"), FILES)
def test_a_correction_leaves_its_features_on(run, taken, record, landlord, text, kept):
    """And so does the one after it, whose onboarding in force takes nothing over."""
    for host in ("new.example.test", "newer.example.test"):
        changed = text.replace('health_host = "app.example.test"', f'health_host = "{host}"')
        assert run(changed, kept=kept).step is Step.PROPOSED
        answer(record)
        assert run(changed, kept=kept).step is Step.ONBOARDED
        assert features(record) == ON
    assert landlord.asked == []


def test_a_database_added_after_it_is_the_only_one_created(run, taken, record, landlord):
    assert run(WITH_ANOTHER_DATABASE).step is Step.PROPOSED
    answer(record)
    assert run(WITH_ANOTHER_DATABASE).step is Step.ONBOARDED
    assert [ask.resource for _, ask in landlord.asked] == [ANOTHER_DATABASE]
    assert features(record) == ON


@pytest.mark.parametrize("health", [CheckAnswer.COULDNT_CHECK, CheckAnswer.FAILED])
def test_an_app_thats_down_is_never_proposed_with_deploy_off(run, taken, record, app, health):
    """Release may never have deployed it, and a server in front of it may answer for it."""
    app.running_commit = RunningCommitAnswer(Report.COULDNT_CHECK, reason="answered 503")
    app.health = HealthAnswer(health, reason="answered 503")
    added = list(record.kept)
    for text in (NO_CREATES, WITH_ANOTHER_DATABASE):
        outcome = run(text)
        assert (outcome.step, "Deploy" in outcome.reason) == (Step.COULDNT_CHECK, True)
    assert record.kept == added


def test_something_it_lacks_now_is_still_proposed(run, taken, record, repository):
    repository.files["Dockerfile"] = GitHubAnswer("Dockerfile", Read.NOT_THERE)
    assert run(NO_CREATES).step is Step.PROPOSED
    answer(record)
    run(NO_CREATES)
    assert features(record) == (ReadyFor.UPDATE, ReadyFor.BACKUPS)


@pytest.mark.parametrize("was", [APP_ID, DATABASE_ID])
def test_another_app_or_database_by_a_name_already_taken_over_is_refused(
    run, taken, record, landlord, was
):
    added = list(record.kept)
    kept = json.loads(json.dumps(kept_list()).replace(was, "another-uuid"))
    outcome = run(TAKES_OVER.replace(was, "another-uuid"), kept=text_of(kept))
    assert (outcome.step, outcome.reason) == (Step.REFUSED, TAKEN_BEFORE)
    assert (landlord.asked, record.kept) == ([], added)


def test_a_takeover_approved_with_deploy_off_keeps_it_off_until_a_correction(run, runs, record):
    """As the release before this proposed each one, whatever the app's own checks found."""
    run(TAKES_OVER, kept=KEPT)
    there = Missing(existing_item(f"the app {APP}"), AddedBy.OUTSIDE_SDS)
    [proposed] = record.kept
    deploy = (ReadyFor.DEPLOY, CheckAnswer.COULDNT_CHECK)
    record.kept[-1] = replace(
        proposed,
        missing=((ReadyFor.DEPLOY, there), *proposed.missing),
        readiness=tuple(deploy if each[0] is deploy[0] else each for each in proposed.readiness),
    )
    answer(record)
    moved = json.dumps(move_shown(record))
    assert run(TAKES_OVER, kept=KEPT, moved=moved).step is Step.ONBOARDED
    assert ReadyFor.DEPLOY not in features(record)
    assert run(NO_CREATES).step is Step.PROPOSED
    answer(record)
    assert run(NO_CREATES).step is Step.ONBOARDED
    assert ReadyFor.DEPLOY in features(record)


def test_a_database_whose_proof_failed_when_proposed_is_ready_once_its_moved(run, runs, record):
    """The move refuses any database whose backup isn't proven by then."""
    kept = kept_list()
    kept["proofs"] = [proof(DATABASE_ID, "failed", "a has 1 rows, not 2")]
    run(TAKES_OVER, kept=text_of(kept))
    answer(record)
    moved = json.dumps(move_shown(record))
    assert run(TAKES_OVER, kept=text_of(kept), moved=moved).step is Step.ONBOARDED
    force = in_force(record.entries(MEMBER))
    assert force is not None and force.databases_not_ready == (DATABASE,)
    assert run(NO_CREATES).step is Step.PROPOSED
    answer(record)
    run(NO_CREATES)
    assert features(record) == ON
