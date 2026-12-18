"""Onboarding's readiness checks: each feature's passed, failed, and couldn't check, what's missing
and who adds it, and which features are on."""

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.readiness import (
    AddedBy,
    FeatureReadiness,
    Missing,
    ReadyFor,
    Unread,
)
from sds.members_and_directives.readiness_checks import (
    APP_ITEM,
    BEHIND_ITEM,
    CHECKS_ITEM,
    DOCKERFILE_ITEM,
    HEALTH_ITEM,
    LOCK_FILE_ITEM,
    MIGRATIONS_ITEM,
    NOT_YET,
    NPM_ITEM,
    readiness_of,
)
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_rule import NO_RULE, BranchRule, Protection
from sds.modules.github.reader import LOCK_FILE
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from tests.members_and_directives.readiness.conftest import (
    APP,
    CHECKED,
    DATABASE,
    DEPLOYS,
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


def feature(readiness, which):
    [found] = [each for each in readiness.features if each.feature is which]
    return found


def test_a_ready_member_that_deploys_passes_every_feature_and_has_them_all_on(readers):
    readiness = readiness_of(EVERYTHING, frozenset(), readers)
    assert readiness.on == (ReadyFor.UPDATE, ReadyFor.DEPLOY, ReadyFor.BACKUPS, ReadyFor.MIGRATIONS)
    assert readiness.missing == ()


def test_a_member_that_doesnt_deploy_is_checked_for_update_and_backups_alone(readers, app):
    readiness = readiness_of(NOT_DEPLOYED, frozenset(), readers)
    assert [each.feature for each in readiness.features] == [ReadyFor.UPDATE, ReadyFor.BACKUPS]
    assert readiness.on == (ReadyFor.UPDATE, ReadyFor.BACKUPS)
    assert readiness.missing == ()
    assert app.asked == []


def test_the_reads_are_at_the_default_branchs_head(readers, repository, app):
    readiness_of(EVERYTHING, frozenset(), readers)
    assert ("file_at", HEAD, LOCK_FILE) in repository.asked
    assert ("file_at", HEAD, "Dockerfile") in repository.asked
    assert ("protection", "main") in repository.asked
    assert app.asked == [
        ("running_commit", "app.example.test", "/commit"),
        ("health", "app.example.test", "/health"),
    ]


# Update.


def test_no_lock_file_fails_update_with_it_missing(readers, repository):
    repository.files[LOCK_FILE] = NOT_THERE
    readiness = readiness_of(EVERYTHING, frozenset(), readers)
    update = feature(readiness, ReadyFor.UPDATE)
    assert update.answer is Answer.FAILED
    assert update.missing == (Missing(LOCK_FILE_ITEM, AddedBy.OUTSIDE_SDS),)
    assert ReadyFor.UPDATE not in readiness.on


def test_a_branch_that_requires_no_check_fails_update(readers, repository):
    repository.protected = answer("rule", Protection(NO_RULE, ()))
    update = feature(readiness_of(NOT_DEPLOYED, frozenset(), readers), ReadyFor.UPDATE)
    assert update.answer is Answer.FAILED
    assert update.missing == (Missing(CHECKS_ITEM, AddedBy.OUTSIDE_SDS),)


def test_a_footprint_that_doesnt_name_npm_fails_update(readers, repository):
    update = feature(
        readiness_of(
            footprint(NO_DEPLOY.replace("npm = true", "npm = false")), frozenset(), readers
        ),
        ReadyFor.UPDATE,
    )
    assert update.missing == (Missing(NPM_ITEM, AddedBy.OUTSIDE_SDS),)
    assert ("file_at", HEAD, LOCK_FILE) not in repository.asked


def test_a_lock_file_github_wont_show_is_couldnt_check_with_its_status(readers, repository):
    repository.files[LOCK_FILE] = couldnt("the lock file", status=403)
    update = feature(readiness_of(NOT_DEPLOYED, frozenset(), readers), ReadyFor.UPDATE)
    assert update.answer is Answer.COULDNT_CHECK
    assert update.unread == (Unread("the lock file", "GitHub answered 403", 403),)
    assert update.missing == ()


def test_a_head_that_cant_be_read_is_couldnt_check_for_every_file(readers, repository):
    repository.head = couldnt("the head", status=502, reason="GitHub answered 502")
    readiness = readiness_of(EVERYTHING, frozenset(), readers)
    for which in (ReadyFor.UPDATE, ReadyFor.DEPLOY):
        assert feature(readiness, which).answer is Answer.COULDNT_CHECK
        assert Unread("the head", "GitHub answered 502", 502) in feature(readiness, which).unread
    assert not any(asked[0] == "file_at" for asked in repository.asked)


def test_a_failed_item_outranks_one_that_couldnt_be_checked(readers, repository):
    repository.files[LOCK_FILE] = NOT_THERE
    repository.protected = couldnt("the rule", status=404)
    update = feature(readiness_of(NOT_DEPLOYED, frozenset(), readers), ReadyFor.UPDATE)
    assert update.answer is Answer.FAILED
    assert update.missing == (Missing(LOCK_FILE_ITEM, AddedBy.OUTSIDE_SDS),)
    assert [each.status for each in update.unread] == [404]


# Deploy.


def test_no_dockerfile_fails_deploy(readers, repository):
    repository.files["Dockerfile"] = NOT_THERE
    deploy = feature(readiness_of(EVERYTHING, frozenset(), readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.FAILED
    assert deploy.missing == (Missing(DOCKERFILE_ITEM, AddedBy.OUTSIDE_SDS),)


def test_a_health_address_that_fails_fails_deploy(readers, app):
    app.health = HealthAnswer(Answer.FAILED, reason="the app answered 500, not 200")
    deploy = feature(readiness_of(EVERYTHING, frozenset(), readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.FAILED
    assert deploy.missing == (Missing(HEALTH_ITEM, AddedBy.OUTSIDE_SDS),)


def test_a_pull_request_branch_that_takes_one_behind_it_fails_deploy(readers, repository):
    loose = BranchRule(pull_request=True, behind_refused=False)
    repository.protected = answer("rule", Protection(loose, CHECKED.required))
    readiness = readiness_of(EVERYTHING, frozenset(), readers)
    assert feature(readiness, ReadyFor.DEPLOY).missing == (
        Missing(BEHIND_ITEM, AddedBy.OUTSIDE_SDS),
    )
    assert ReadyFor.UPDATE in readiness.on


def test_a_branch_that_requires_no_pull_request_needs_no_rule_for_one(readers, repository):
    unreviewed = BranchRule(pull_request=False, behind_refused=False)
    repository.protected = answer("rule", Protection(unreviewed, CHECKED.required))
    deploy = feature(readiness_of(EVERYTHING, frozenset(), readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.PASSED


def test_a_running_commit_that_cant_be_read_is_couldnt_check(readers, app):
    reason = "the app answered 404, not 200"
    app.running_commit = RunningCommitAnswer(Report.COULDNT_CHECK, reason=reason)
    deploy = feature(readiness_of(EVERYTHING, frozenset(), readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.COULDNT_CHECK
    assert deploy.unread == (Unread("the app's running commit", reason),)


def test_a_health_read_that_gets_no_answer_is_couldnt_check(readers, app):
    app.health = HealthAnswer(Answer.COULDNT_CHECK, reason="no answer: TimeoutError")
    deploy = feature(readiness_of(EVERYTHING, frozenset(), readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.COULDNT_CHECK


def test_an_app_onboarding_creates_is_couldnt_check_and_never_read(readers, app):
    readiness = readiness_of(EVERYTHING, frozenset({APP}), readers)
    deploy = feature(readiness, ReadyFor.DEPLOY)
    assert deploy.answer is Answer.COULDNT_CHECK
    assert deploy.missing == (Missing(APP_ITEM, AddedBy.ONBOARDING),)
    assert deploy.unread == (
        Unread("the app's running commit", NOT_YET),
        Unread("the app's health", NOT_YET),
    )
    assert app.asked == []
    assert ReadyFor.DEPLOY not in readiness.on
    assert readiness.missing == (Missing(APP_ITEM, AddedBy.ONBOARDING),)


def test_an_app_onboarding_creates_with_no_dockerfile_fails_and_still_lists_the_app(
    readers, repository
):
    repository.files["Dockerfile"] = NOT_THERE
    deploy = feature(readiness_of(EVERYTHING, frozenset({APP}), readers), ReadyFor.DEPLOY)
    assert deploy.answer is Answer.FAILED
    assert deploy.missing == (
        Missing(DOCKERFILE_ITEM, AddedBy.OUTSIDE_SDS),
        Missing(APP_ITEM, AddedBy.ONBOARDING),
    )


# Backups.


def test_a_database_off_the_landlords_list_fails_backups(readers, landlords_list):
    landlords_list.answers[DATABASE] = Answer.FAILED
    backups = feature(readiness_of(NOT_DEPLOYED, frozenset(), readers), ReadyFor.BACKUPS)
    assert backups.answer is Answer.FAILED
    assert backups.missing == (
        Missing(f"the database {DATABASE} on the landlord's list", AddedBy.OUTSIDE_SDS),
    )


def test_a_landlords_list_that_cant_be_read_is_couldnt_check(readers, landlords_list):
    landlords_list.answers[DATABASE] = Answer.COULDNT_CHECK
    backups = feature(readiness_of(NOT_DEPLOYED, frozenset(), readers), ReadyFor.BACKUPS)
    assert backups.answer is Answer.COULDNT_CHECK
    assert backups.missing == ()


def test_a_database_onboarding_creates_is_missing_and_never_asked(readers, landlords_list):
    backups = feature(readiness_of(NOT_DEPLOYED, frozenset({DATABASE}), readers), ReadyFor.BACKUPS)
    assert backups.answer is Answer.COULDNT_CHECK
    assert backups.missing == (Missing(f"the database {DATABASE}", AddedBy.ONBOARDING),)
    assert landlords_list.asked == []


def test_a_member_with_no_database_passes_backups(readers):
    text = NO_DEPLOY.replace(f'databases = ["{DATABASE}"]\n', "")
    backups = feature(readiness_of(footprint(text), frozenset(), readers), ReadyFor.BACKUPS)
    assert backups.answer is Answer.PASSED


# Migrations.


def test_an_app_that_deploys_with_no_migrations_fails_migrations(readers):
    migrations = feature(
        readiness_of(footprint(NO_DEPLOY + DEPLOYS), frozenset(), readers), ReadyFor.MIGRATIONS
    )
    assert migrations.answer is Answer.FAILED
    assert migrations.missing == (Missing(MIGRATIONS_ITEM, AddedBy.OUTSIDE_SDS),)


def test_migrations_for_a_footprint_that_doesnt_name_npm_fail(readers):
    text = (NO_DEPLOY + DEPLOYS + MIGRATIONS).replace("npm = true", "npm = false")
    migrations = feature(readiness_of(footprint(text), frozenset(), readers), ReadyFor.MIGRATIONS)
    assert migrations.missing == (Missing(NPM_ITEM, AddedBy.OUTSIDE_SDS),)


# The result.


def test_the_missing_list_holds_each_item_once_in_feature_order(readers, repository):
    repository.files[LOCK_FILE] = NOT_THERE
    repository.files["Dockerfile"] = NOT_THERE
    readiness = readiness_of(EVERYTHING, frozenset({APP, DATABASE}), readers)
    assert readiness.missing == (
        Missing(LOCK_FILE_ITEM, AddedBy.OUTSIDE_SDS),
        Missing(DOCKERFILE_ITEM, AddedBy.OUTSIDE_SDS),
        Missing(APP_ITEM, AddedBy.ONBOARDING),
        Missing(f"the database {DATABASE}", AddedBy.ONBOARDING),
    )
    assert readiness.on == (ReadyFor.MIGRATIONS,)


@pytest.mark.parametrize("creates", [frozenset({"another-resource"}), {APP}, frozenset({1})])
def test_creates_names_only_the_footprints_app_and_databases(readers, creates):
    with pytest.raises(ValueError, match="creates"):
        readiness_of(EVERYTHING, creates, readers)


def test_an_app_that_doesnt_deploy_cant_be_created(readers):
    with pytest.raises(ValueError, match="creates"):
        readiness_of(NOT_DEPLOYED, frozenset({APP}), readers)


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
