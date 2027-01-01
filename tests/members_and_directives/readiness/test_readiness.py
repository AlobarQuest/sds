"""Onboarding's readiness checks: each feature's passed, failed, and couldn't check, what's missing
and who adds it, and which features are on."""

import pytest

from sds.checks.result import Answer, Result
from sds.members_and_directives.onboarding_proposal import ToCreate, features_on
from sds.members_and_directives.readiness import (
    ADDRESSES_ITEM,
    TAKING_IT_OVER,
    AddedBy,
    FeatureReadiness,
    Missing,
    ReadyFor,
    Unread,
)
from sds.members_and_directives.readiness_checks import (
    APP_ITEM,
    BEHIND_ITEM,
    BUILDABLE_ITEM,
    DOCKERFILE_ITEM,
    DOWN,
    HEALTH_ITEM,
    MIGRATIONS_ITEM,
    NOT_YET,
    https_item,
    readiness_of,
)
from sds.members_and_directives.readiness_found import HEAD as HEAD_ITEM
from sds.members_and_directives.update_readiness import LOCK_FILE_ITEM, NPM_ITEM
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_rule import BranchRule, Protection
from sds.modules.health.answers import HealthAnswer
from sds.modules.https_redirect.reader import REDIRECT_CHECK
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.record.onboarding_entries import OnboardingProposed
from tests.members_and_directives.readiness.conftest import (
    APP,
    CHECKED,
    DATABASE,
    DEPLOYS,
    DOCKERFILE_TEXT,
    HEAD,
    MIGRATIONS,
    NO_DEPLOY,
    answer,
    couldnt,
    footprint,
)

EVERYTHING = footprint(NO_DEPLOY + DEPLOYS + MIGRATIONS)
NOT_DEPLOYED = footprint(NO_DEPLOY)
NOT_THERE = GitHubAnswer("a file", Read.NOT_THERE)
CREATED_APP = Missing(APP_ITEM, AddedBy.ONBOARDING)
CREATED_DATABASE = Missing(f"the database {DATABASE}", AddedBy.ONBOARDING)


ADDRESSES = Missing(ADDRESSES_ITEM, AddedBy.ONBOARDING)


NOTHING = ToCreate(app=None, databases=())


def on(entry, readiness):
    """The features on once the client approves the onboarding proposed from `readiness`."""
    return features_on(OnboardingProposed.of(entry, readiness, NOTHING, None).content())


def feature(readiness, which):
    [found] = [each for each in readiness.features if each.feature is which]
    return found


def test_a_ready_member_onboarding_creates_has_every_feature_on(readers):
    readiness = readiness_of(EVERYTHING, frozenset({APP, DATABASE}), False, readers)
    assert on(EVERYTHING, readiness) == tuple(ReadyFor)
    assert readiness.missing == (CREATED_APP, ADDRESSES, CREATED_DATABASE)


def test_a_member_that_doesnt_deploy_is_checked_for_update_and_backups_alone(readers, app):
    readiness = readiness_of(NOT_DEPLOYED, frozenset({DATABASE}), False, readers)
    assert [each.feature for each in readiness.features] == [ReadyFor.UPDATE, ReadyFor.BACKUPS]
    assert on(NOT_DEPLOYED, readiness) == (ReadyFor.UPDATE, ReadyFor.BACKUPS)
    assert readiness.missing == (CREATED_DATABASE,)
    assert app.asked == []


def test_the_reads_are_at_the_default_branchs_head(readers, repository, app):
    readiness_of(EVERYTHING, frozenset(), False, readers)
    assert ("manifest_text", HEAD) in repository.asked
    assert ("locked_versions", HEAD, "is-odd", "left-pad") in repository.asked
    assert ("text_at", HEAD, "Dockerfile") in repository.asked
    assert ("protection", "main") in repository.asked
    assert app.asked == [
        ("running_commit", "app.example.test", "/commit"),
        ("health", "app.example.test", "/health"),
        ("https", "app.example.test"),
    ]


def test_a_head_that_cant_be_read_is_couldnt_check_for_every_file(readers, repository):
    repository.head = couldnt("the head", status=502, reason="GitHub answered 502")
    readiness = readiness_of(EVERYTHING, frozenset(), False, readers)
    for which in (ReadyFor.UPDATE, ReadyFor.DEPLOY):
        assert feature(readiness, which).answer is Answer.COULDNT_CHECK
        assert Unread(HEAD_ITEM, "GitHub answered 502", 502) in feature(readiness, which).unread
    reads = {"text_at", "manifest_text", "locked_versions"}
    assert not any(asked[0] in reads for asked in repository.asked)


# Deploy.


def test_no_dockerfile_fails_deploy(readers, repository):
    repository.files["Dockerfile"] = NOT_THERE
    deploy = feature(readiness_of(EVERYTHING, frozenset(), False, readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.FAILED
    assert Missing(DOCKERFILE_ITEM, AddedBy.OUTSIDE_SDS) in deploy.missing


@pytest.mark.parametrize("taken_over", [frozenset(), frozenset({APP})])
def test_a_dockerfile_that_needs_buildkit_fails_deploy_with_why(readers, repository, taken_over):
    needs = f"{DOCKERFILE_TEXT}RUN --mount=type=cache,target=/made-up npm ci\n"
    repository.files["Dockerfile"] = answer("Dockerfile", needs)
    readiness = readiness_of(EVERYTHING, frozenset(), False, readers, taken_over=taken_over)
    deploy = feature(readiness, ReadyFor.DEPLOY)
    assert deploy.answer is Answer.FAILED
    why = f"{BUILDABLE_ITEM}: it needs BuildKit: line 2 uses --mount on RUN"
    assert Missing(why, AddedBy.OUTSIDE_SDS) in deploy.missing


def test_a_dockerfile_that_cant_be_judged_is_couldnt_check(readers, repository):
    repository.files["Dockerfile"] = answer("Dockerfile", "RUN made-up\n")
    readiness = readiness_of(EVERYTHING, frozenset(), False, readers, created=frozenset({APP}))
    deploy = feature(readiness, ReadyFor.DEPLOY)
    assert deploy.answer is Answer.COULDNT_CHECK
    assert deploy.unread == (Unread(DOCKERFILE_ITEM, "the Dockerfile has no FROM line"),)


def test_a_health_address_that_fails_fails_deploy(readers, app):
    app.health = HealthAnswer(Answer.FAILED, reason="the app answered 500, not 200")
    deploy = feature(readiness_of(EVERYTHING, frozenset(), False, readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.FAILED
    assert Missing(HEALTH_ITEM, AddedBy.OUTSIDE_SDS) in deploy.missing


def test_each_public_host_is_read_once_for_its_redirect_to_https(readers, app):
    two_hosts = footprint(
        NO_DEPLOY
        + DEPLOYS.replace('health_host = "app.example.test"', 'health_host = "h.example.test"')
    )
    readiness_of(two_hosts, frozenset(), False, readers)
    assert [each for each in app.asked if each[0] == "https"] == [
        ("https", "app.example.test"),
        ("https", "h.example.test"),
    ]


def test_a_host_that_doesnt_redirect_plain_http_to_https_fails_deploy(readers, app):
    app.https = Result(REDIRECT_CHECK, Answer.FAILED, "plain HTTP answered 200, not a redirect")
    deploy = feature(readiness_of(EVERYTHING, frozenset(), False, readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.FAILED
    assert Missing(https_item("app.example.test"), AddedBy.OUTSIDE_SDS) in deploy.missing


def test_a_redirect_read_that_cant_be_made_is_couldnt_check(readers, app):
    reason = "plain HTTP got no answer: TimeoutError"
    app.https = Result(REDIRECT_CHECK, Answer.COULDNT_CHECK, reason)
    deploy = feature(readiness_of(EVERYTHING, frozenset(), False, readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.COULDNT_CHECK
    assert Unread("the app's HTTPS at app.example.test", reason) in deploy.unread


def test_a_pull_request_branch_that_takes_one_behind_it_fails_deploy(readers, repository):
    loose = BranchRule(pull_request=True, behind_refused=False)
    repository.protected = answer("rule", Protection(loose, CHECKED.required))
    readiness = readiness_of(EVERYTHING, frozenset(), False, readers)
    assert Missing(BEHIND_ITEM, AddedBy.OUTSIDE_SDS) in feature(readiness, ReadyFor.DEPLOY).missing
    assert ReadyFor.UPDATE in on(EVERYTHING, readiness)


def test_a_branch_that_requires_no_pull_request_needs_no_rule_for_one(readers, repository):
    unreviewed = BranchRule(pull_request=False, behind_refused=False)
    repository.protected = answer("rule", Protection(unreviewed, CHECKED.required))
    deploy = feature(readiness_of(EVERYTHING, frozenset(), False, readers), ReadyFor.DEPLOY)
    assert Missing(BEHIND_ITEM, AddedBy.OUTSIDE_SDS) not in deploy.missing


def test_a_running_commit_that_cant_be_read_is_couldnt_check(readers, app):
    reason = "the app answered 404, not 200"
    app.running_commit = RunningCommitAnswer(Report.COULDNT_CHECK, reason=reason)
    deploy = feature(readiness_of(EVERYTHING, frozenset(), False, readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.COULDNT_CHECK
    assert deploy.unread[0] == Unread("the app's running commit", reason)


def test_a_health_read_that_gets_no_answer_is_couldnt_check(readers, app):
    app.health = HealthAnswer(Answer.COULDNT_CHECK, reason="no answer: TimeoutError")
    deploy = feature(readiness_of(EVERYTHING, frozenset(), False, readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.COULDNT_CHECK


def test_an_app_onboarding_creates_is_couldnt_check_and_never_read(readers, app):
    readiness = readiness_of(EVERYTHING, frozenset({APP}), False, readers)
    deploy = feature(readiness, ReadyFor.DEPLOY)
    assert deploy.answer is Answer.COULDNT_CHECK
    assert deploy.missing == (CREATED_APP, ADDRESSES)
    assert deploy.unread == (
        Unread("the app's running commit", NOT_YET),
        Unread("the app's health", NOT_YET),
        Unread("the app's HTTPS", NOT_YET),
    )
    assert app.asked == []
    assert ReadyFor.DEPLOY in on(EVERYTHING, readiness)


def test_an_app_that_exists_is_never_passed_and_taking_it_over_is_missing(readers):
    deploy = feature(
        readiness_of(EVERYTHING, frozenset({DATABASE}), False, readers), ReadyFor.DEPLOY
    )
    assert deploy.answer is Answer.COULDNT_CHECK
    assert deploy.missing == (
        Missing(f"the app {APP}, which exists: {TAKING_IT_OVER}", AddedBy.OUTSIDE_SDS),
    )
    assert Unread(f"whether the app {APP} is SDS's", TAKING_IT_OVER) in deploy.unread


def test_an_app_onboarding_creates_with_no_dockerfile_fails_and_still_lists_the_app(
    readers, repository
):
    repository.files["Dockerfile"] = NOT_THERE
    deploy = feature(readiness_of(EVERYTHING, frozenset({APP}), False, readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.FAILED
    assert deploy.missing == (Missing(DOCKERFILE_ITEM, AddedBy.OUTSIDE_SDS), CREATED_APP)


@pytest.mark.parametrize("unread", ["head", "protected"])
def test_an_app_onboarding_creates_keeps_deploy_off_while_what_can_be_read_isnt(
    readers, repository, unread
):
    setattr(repository, unread, couldnt("GitHub's", status=502))
    readiness = readiness_of(EVERYTHING, frozenset({APP, DATABASE}), False, readers)
    assert ADDRESSES not in readiness.missing
    now_on = on(EVERYTHING, readiness)
    assert ReadyFor.DEPLOY not in now_on and ReadyFor.MIGRATIONS not in now_on


# Backups.


def test_a_database_that_exists_is_couldnt_check_and_taking_it_over_is_missing(readers):
    backups = feature(readiness_of(NOT_DEPLOYED, frozenset(), False, readers), ReadyFor.BACKUPS)
    assert backups.answer is Answer.COULDNT_CHECK
    assert backups.missing == (
        Missing(f"the database {DATABASE}, which exists: {TAKING_IT_OVER}", AddedBy.OUTSIDE_SDS),
    )


def test_a_database_onboarding_creates_is_missing_and_couldnt_check(readers):
    backups = feature(
        readiness_of(NOT_DEPLOYED, frozenset({DATABASE}), False, readers), ReadyFor.BACKUPS
    )
    assert backups.answer is Answer.COULDNT_CHECK
    assert backups.missing == (CREATED_DATABASE,)


def test_a_member_with_no_database_passes_backups(readers):
    text = NO_DEPLOY.replace(f'databases = ["{DATABASE}"]\n', "")
    backups = feature(readiness_of(footprint(text), frozenset(), False, readers), ReadyFor.BACKUPS)
    assert backups.answer is Answer.PASSED


# Migrations.


def test_an_app_that_deploys_with_no_migrations_fails_migrations(readers):
    migrations = feature(
        readiness_of(footprint(NO_DEPLOY + DEPLOYS), frozenset(), False, readers),
        ReadyFor.MIGRATIONS,
    )
    assert migrations.answer is Answer.FAILED
    assert migrations.missing == (Missing(MIGRATIONS_ITEM, AddedBy.OUTSIDE_SDS),)


def test_migrations_for_a_footprint_that_doesnt_name_npm_fail(readers):
    text = (NO_DEPLOY + DEPLOYS + MIGRATIONS).replace("npm = true", "npm = false")
    migrations = feature(
        readiness_of(footprint(text), frozenset(), False, readers), ReadyFor.MIGRATIONS
    )
    assert migrations.missing == (Missing(NPM_ITEM, AddedBy.OUTSIDE_SDS),)


# The result.


def test_the_missing_list_holds_each_item_once_in_feature_order(readers, repository):
    repository.locked = NOT_THERE
    repository.files["Dockerfile"] = NOT_THERE
    readiness = readiness_of(EVERYTHING, frozenset({APP, DATABASE}), False, readers)
    assert readiness.missing == (
        Missing(LOCK_FILE_ITEM, AddedBy.OUTSIDE_SDS),
        Missing(DOCKERFILE_ITEM, AddedBy.OUTSIDE_SDS),
        CREATED_APP,
        CREATED_DATABASE,
    )
    assert on(EVERYTHING, readiness) == (ReadyFor.BACKUPS,)


@pytest.mark.parametrize("creates", [frozenset({"another-resource"}), {APP}, frozenset({1})])
def test_creates_names_only_the_footprints_app_and_databases(readers, creates):
    with pytest.raises(ValueError, match="creates"):
        readiness_of(EVERYTHING, creates, False, readers)


def test_an_app_that_doesnt_deploy_cant_be_created(readers):
    with pytest.raises(ValueError, match="creates"):
        readiness_of(NOT_DEPLOYED, frozenset({APP}), False, readers)


@pytest.mark.parametrize(
    ("answer_", "missing", "unread"),
    [
        (Answer.PASSED, (Missing("x", AddedBy.OUTSIDE_SDS),), ()),
        (Answer.PASSED, (), (Unread("x", "why"),)),
        (Answer.FAILED, (), ()),
        (Answer.COULDNT_CHECK, (Missing("x", AddedBy.ONBOARDING),), ()),
    ],
)
def test_a_features_answer_agrees_with_what_it_lists(answer_, missing, unread):
    with pytest.raises(ValueError):
        FeatureReadiness(ReadyFor.UPDATE, answer_, missing, unread)


def test_a_feature_readiness_cant_be_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(FeatureReadiness(ReadyFor.UPDATE, Answer.PASSED))


# What onboarding created for the member before.


def test_a_database_onboarding_created_before_passes_backups(readers):
    created = frozenset({DATABASE})
    readiness = readiness_of(NOT_DEPLOYED, frozenset(), False, readers, created)
    assert feature(readiness, ReadyFor.BACKUPS) == FeatureReadiness(ReadyFor.BACKUPS, Answer.PASSED)


def test_an_app_onboarding_created_that_isnt_deployed_yet_keeps_deploy_on_and_isnt_read_further(
    readers, app
):
    app.running_commit = RunningCommitAnswer(Report.COULDNT_CHECK, reason="no answer")
    readiness = readiness_of(EVERYTHING, frozenset(), False, readers, frozenset({APP, DATABASE}))
    assert feature(readiness, ReadyFor.DEPLOY).missing == (ADDRESSES,)
    assert ReadyFor.DEPLOY in on(EVERYTHING, readiness)
    assert app.asked == [("running_commit", "app.example.test", "/commit")]


def test_an_app_onboarding_created_thats_deployed_and_now_down_isnt_one_not_deployed_yet(
    readers, app, deploys
):
    deploys.deployed = True
    app.running_commit = RunningCommitAnswer(Report.COULDNT_CHECK, reason="no answer")
    readiness = readiness_of(EVERYTHING, frozenset(), False, readers, frozenset({APP, DATABASE}))
    deploy = feature(readiness, ReadyFor.DEPLOY)
    assert (deploy.answer, deploy.missing) == (Answer.COULDNT_CHECK, ())
    assert {each.reason for each in deploy.unread} == {DOWN}
    assert ReadyFor.DEPLOY not in on(EVERYTHING, readiness)


def test_an_app_onboarding_created_before_is_read_at_its_addresses(readers, app):
    created = frozenset({APP, DATABASE})
    readiness = readiness_of(EVERYTHING, frozenset(), False, readers, created)
    assert feature(readiness, ReadyFor.DEPLOY).answer is Answer.PASSED
    app.health = HealthAnswer(Answer.FAILED, reason="the app answered 500, not 200")
    readiness = readiness_of(EVERYTHING, frozenset(), False, readers, created)
    deploy = feature(readiness, ReadyFor.DEPLOY)
    assert (deploy.answer, deploy.missing) == (
        Answer.FAILED,
        (Missing(HEALTH_ITEM, AddedBy.OUTSIDE_SDS),),
    )
