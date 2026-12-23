"""Intake's npm reporter: a newer release of a member's dependency starts Update work, through the
"something happened" door, and nothing else does."""

from sds.intake.answers import Refusal, Taken
from sds.intake.kinds_of_fact import NPM_NEWER_VERSION
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.kinds_of_change import (
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.modules.toolchain import npm
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Happened
from sds.record.member_entries import Reported
from tests.intake.npm.conftest import NAMED, NOW


def test_a_newer_release_within_its_major_starts_work(reporter, registry, works, member_record):
    registry.versions["left-pad"] = "1.4.0"
    [answer] = reporter.report(NOW)
    assert answer.answer.taken is Taken.STORED
    [first] = works.entries(answer.answer.work)
    assert type(first) is Happened
    assert (first.client, first.member, first.kind) == (
        NAMED.client,
        NAMED.name,
        WITHIN_ITS_MAJOR_VERSION.name,
    )
    assert first.by.kind is ActorKind.MODULE
    [_, fact] = member_record.entries(NAMED)
    assert type(fact) is Reported
    assert fact.kind == NPM_NEWER_VERSION.name
    assert dict(fact.values) == {"dependency": "left-pad", "locked": "1.3.0", "latest": "1.4.0"}


def test_a_newer_major_release_starts_work_to_a_new_major(reporter, registry, works):
    registry.versions["left-pad"] = "2.0.0"
    [answer] = reporter.report(NOW)
    assert works.entries(answer.answer.work)[0].kind == TO_A_NEW_MAJOR_VERSION.name


def test_a_newer_release_make_cant_move_to_is_refused_and_starts_nothing(
    reporter, dependencies, registry, works, member_record
):
    registry.versions["left-pad"] = "1.4.0"
    dependencies.refused["left-pad"] = npm.Refusal.NOT_A_KEPT_FORM
    [answer] = reporter.report(NOW)
    assert answer.answer.refusal is Refusal.CANT_UPDATE
    assert npm.Refusal.NOT_A_KEPT_FORM.value in answer.answer.reason
    assert works.kept == []
    assert [entry.kind for entry in member_record.entries(NAMED)] == [None]


def test_a_dependency_make_cant_update_with_nothing_newer_reports_nothing(reporter, dependencies):
    dependencies.refused["left-pad"] = npm.Refusal.HAS_WORKSPACES
    assert reporter.report(NOW) == ()


def test_the_same_version_reports_nothing(reporter, works, member_record):
    assert reporter.report(NOW) == ()
    assert works.kept == []
    # The read itself, which has no kind, so it starts nothing.
    assert [entry.kind for entry in member_record.entries(NAMED)] == [None]


def test_an_older_release_reports_nothing(reporter, registry, works):
    registry.versions["left-pad"] = "1.2.9"
    assert reporter.report(NOW) == ()
    assert works.kept == []


def test_a_failed_read_of_the_locked_versions_is_couldnt_check_and_starts_nothing(
    reporter, dependencies, works
):
    dependencies.raises = OSError("zz-github-said")
    [answer] = reporter.report(NOW)
    assert answer.answer.taken is Taken.COULDNT_CHECK
    assert "OSError" in answer.answer.reason
    assert "zz-github-said" not in answer.answer.reason
    assert works.kept == []


def test_a_failed_registry_read_is_couldnt_check_for_that_dependency_alone(
    reporter, dependencies, registry, works
):
    dependencies.locked = {"left-pad": "1.3.0", "is-odd": "3.0.1"}
    registry.versions["left-pad"] = "1.4.0"
    answers = reporter.report(NOW)
    taken = {answer.dependency: answer.answer.taken for answer in answers}
    assert taken == {"left-pad": Taken.STORED, "is-odd": Taken.COULDNT_CHECK}
    assert len(works.kept) == 1


def test_members_that_cant_be_read_are_couldnt_check(reporter, registry, works):
    registry.versions["left-pad"] = "1.4.0"
    reporter.members = lambda: Unread("the footprints couldn't be read")
    [answer] = reporter.report(NOW)
    assert answer.answer.taken is Taken.COULDNT_CHECK
    assert works.kept == []


def test_the_npm_members_that_cant_be_listed_are_couldnt_check(reporter, dependencies):
    dependencies.npm_members = lambda: (_ for _ in ()).throw(OSError("zz"))
    [answer] = reporter.report(NOW)
    assert answer.member is None
    assert answer.answer.taken is Taken.COULDNT_CHECK
