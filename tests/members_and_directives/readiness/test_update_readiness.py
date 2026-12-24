"""Onboarding's readiness for Update: what the later stages can't serve is a reason here, in words
the client can act on, and what couldn't be read is neither passed nor a refusal."""

import json
from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.readiness import AddedBy, Missing, ReadyFor, Unread
from sds.members_and_directives.readiness_checks import readiness_of
from sds.members_and_directives.update_readiness import (
    CHECKS_ITEM,
    LOCK_FILE_ITEM,
    MANIFEST_ITEM,
    MERGE_ITEM,
    NONE_RAN_ITEM,
    NOT_PUSHED,
    NPM_ITEM,
    PUSHED,
    REVIEW_ITEM,
    SECRETS_ITEM,
    WORKSPACES_ITEM,
)
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_rule import NO_RULE, Protection
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.pushed_checks import Ran
from tests.members_and_directives.readiness.conftest import (
    CHECKED,
    HEAD,
    NO_DEPLOY,
    STRICT,
    answer,
    couldnt,
    footprint,
)

NOT_THERE = GitHubAnswer("a file", Read.NOT_THERE)
MARKER = "zz-marker"


@pytest.fixture
def update(readers):
    """Update's readiness, with the Warden's answer about the checks' secrets."""

    def run(text=NO_DEPLOY, holds_secrets=False):
        readiness = readiness_of(footprint(text), frozenset(), holds_secrets, readers)
        [found] = [each for each in readiness.features if each.feature is ReadyFor.UPDATE]
        return found

    return run


def outside(what):
    return Missing(what, AddedBy.OUTSIDE_SDS)


def unusable(reason):
    return GitHubAnswer("a file", Read.COULDNT_CHECK, reason=reason, unusable=True)


def on_manifest(repository, **manifest):
    repository.manifest = answer("manifest", json.dumps(manifest))


def test_a_member_the_later_stages_can_serve_passes(update):
    assert update().answer is Answer.PASSED


def test_a_footprint_that_doesnt_name_npm_fails_and_no_branch_is_pushed(update, repository, push):
    found = update(NO_DEPLOY.replace("npm = true", "npm = false"))
    assert (found.answer, found.missing) == (Answer.FAILED, (outside(NPM_ITEM),))
    assert "manifest_text" not in [asked[0] for asked in repository.asked]
    assert push.asked == []


# npm's two files.


def test_no_manifest_and_no_lock_file_are_each_missing(update, repository):
    repository.manifest = repository.locked = NOT_THERE
    found = update()
    assert found.answer is Answer.FAILED
    assert found.missing == (outside(MANIFEST_ITEM), outside(LOCK_FILE_ITEM))


def test_workspaces_are_a_reason(update, repository):
    on_manifest(repository, workspaces=["a"], dependencies={"left-pad": "^1.0.0"})
    found = update()
    assert (found.answer, found.missing) == (Answer.FAILED, (outside(WORKSPACES_ITEM),))


def test_workspaces_with_no_dependency_are_a_reason(update, repository):
    on_manifest(repository, workspaces=["a"])
    assert update().missing == (outside(WORKSPACES_ITEM),)


@pytest.mark.parametrize("spec", ["*", ">=1.0.0", "1.x", "latest", f"git+https://{MARKER}@x.test"])
def test_a_loose_version_is_a_reason_that_names_the_dependency_and_not_its_text(
    update, repository, spec
):
    on_manifest(repository, dependencies={"left-pad": spec, "is-odd": "1.0.0"})
    found = update()
    assert found.answer is Answer.FAILED
    [item] = found.missing
    assert "left-pad" in item.what and "is-odd" not in item.what
    assert "^1.2.3" in item.what and MARKER not in item.what


def test_a_dependency_in_two_sections_is_a_reason(update, repository):
    specs = {"left-pad": "1.0.0"}
    on_manifest(repository, dependencies=specs, peerDependencies=specs)
    [item] = update().missing
    assert "one section" in item.what and "left-pad" in item.what


def test_a_name_that_isnt_npms_is_a_reason_that_doesnt_repeat_it(update, repository):
    on_manifest(repository, dependencies={f"{MARKER} !": "1.0.0"})
    found = update()
    assert found.answer is Answer.FAILED
    assert MARKER not in found.missing[0].what


def test_many_loose_versions_name_the_first_ten(update, repository):
    on_manifest(repository, dependencies={f"d{number:02}": "*" for number in range(12)})
    [item] = update().missing
    assert "d09, and 2 more" in item.what and "d10" not in item.what


def test_a_manifest_that_isnt_npms_shape_is_a_reason(update, repository):
    repository.manifest = answer("manifest", f"{MARKER} isn't JSON")
    found = update()
    assert found.answer is Answer.FAILED
    assert MARKER not in found.missing[0].what


def test_a_lock_file_that_cant_be_used_is_a_reason_that_says_why(update, repository):
    repository.locked = unusable("the lock file is over 4 MiB, the most SDS reads")
    found = update()
    assert found.answer is Answer.FAILED
    assert "over 4 MiB" in found.missing[0].what


def test_a_locked_version_thats_not_a_full_one_is_a_reason(update, repository):
    repository.locked = answer("the lock file", {"left-pad": f"file:{MARKER}", "is-odd": "1.0.0"})
    found = update()
    assert found.answer is Answer.FAILED
    assert "left-pad" in found.missing[0].what and MARKER not in found.missing[0].what


@pytest.mark.parametrize(
    ("which", "item"), [("manifest", MANIFEST_ITEM), ("locked", LOCK_FILE_ITEM)]
)
def test_a_file_github_wont_show_is_couldnt_check_with_its_status(update, repository, which, item):
    setattr(repository, which, couldnt("a file", status=403))
    found = update()
    assert (found.answer, found.missing) == (Answer.COULDNT_CHECK, ())
    assert found.unread == (Unread(item, "GitHub answered 403", 403),)


def test_a_failed_item_outranks_one_that_couldnt_be_checked(update, repository):
    repository.locked = NOT_THERE
    repository.protected = couldnt("the rule", status=404)
    found = update()
    assert (found.answer, found.missing) == (Answer.FAILED, (outside(LOCK_FILE_ITEM),))
    assert [each.status for each in found.unread] == [404]


# The default branch's rule.


def test_a_branch_that_requires_no_check_fails(update, repository):
    repository.protected = answer("rule", Protection(NO_RULE, ()))
    found = update()
    assert (found.answer, found.missing) == (Answer.FAILED, (outside(CHECKS_ITEM),))


def test_a_ruleset_that_refuses_the_way_sds_merges_is_a_reason(update, repository):
    repository.protected = answer("rule", replace(CHECKED, merge_refused=True))
    found = update()
    assert (found.answer, found.missing) == (Answer.FAILED, (outside(MERGE_ITEM),))


def test_a_required_review_is_a_reason(update, repository):
    repository.protected = answer("rule", Protection(STRICT, CHECKED.required, review=True))
    found = update()
    assert (found.answer, found.missing) == (Answer.FAILED, (outside(REVIEW_ITEM),))


# The checks on a branch SDS pushes.


def test_the_branch_is_pushed_at_the_head_for_every_required_check(update, repository, push):
    scan = RequiredCheck("scan", 7)
    repository.protected = answer("rule", Protection(STRICT, CHECKED.required, False, (scan,)))
    update()
    assert push.asked == [(HEAD, (*CHECKED.required, scan))]


def test_no_check_on_the_branch_is_a_reason(update, push):
    push.found = Ran(Answer.FAILED)
    found = update()
    assert (found.answer, found.missing) == (Answer.FAILED, (outside(NONE_RAN_ITEM),))


def test_a_required_check_that_didnt_run_is_named(update, push):
    push.found = Ran(Answer.FAILED, ("lint",))
    [item] = update().missing
    assert "lint" in item.what and "pull request" in item.what


def test_a_check_still_going_is_couldnt_check(update, push):
    push.found = Ran(Answer.COULDNT_CHECK, reason="still going")
    found = update()
    assert (found.answer, found.missing) == (Answer.COULDNT_CHECK, ())
    assert found.unread == (Unread(PUSHED, "still going"),)


def test_a_production_secret_fails_update_and_nothing_is_pushed(update, push):
    found = update(holds_secrets=True)
    assert (found.answer, found.missing) == (Answer.FAILED, (outside(SECRETS_ITEM),))
    assert found.unread == (Unread(PUSHED, NOT_PUSHED),)
    assert push.asked == []


def test_nothing_is_pushed_when_the_required_checks_cant_be_read(update, repository, push):
    repository.protected = couldnt("the rule", status=403)
    assert update().answer is Answer.COULDNT_CHECK
    assert push.asked == []
