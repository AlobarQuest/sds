"""The migrate ask runs only a commit on the branch the hosting deploys the app from (D-126): one
off the branch is refused by name, and a branch read or a compare that fails is couldn't check.
Either way nothing is fetched, built, or run, and nothing is journaled, so a retry checks again.
The branch comes from the same read of the hosting as what the build uses."""

from dataclasses import replace

from sds.identity_and_secrets.landlord_migrate import (
    MIGRATE_PATH,
    Migrate,
    MigrationRun,
    migrate_answer_from,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.landlord.vendors import AppBranch
from tests.landlord.conftest import COMMIT
from tests.landlord.migrate.conftest import ASK_ID, done, migrate_body


def nothing_ran(migrating):
    assert migrating.code.asked == []
    assert migrating.docker.builds == []
    assert migrating.docker.created_runs == []
    assert migrating.journal.read_migration("client-a", ASK_ID) is None


def test_a_commit_on_the_apps_branch_runs(migrating):
    assert migrating.ask(migrate_body()) == (200, done())
    assert migrating.code.compared == [("made-up-owner/a-web", "main", COMMIT)]


def test_a_commit_not_on_the_apps_branch_is_refused_by_name_and_nothing_runs(migrating):
    migrating.code.off_branch.add(COMMIT)
    status, body = migrating.ask(migrate_body())
    assert (status, body) == (403, {"refused": "commit_not_on_branch"})
    nothing_ran(migrating)


def test_the_instance_reads_the_refusal_by_name(migrating):
    migrating.code.off_branch.add(COMMIT)
    status, raw = migrating.running.ask(MIGRATE_PATH, migrate_body())
    run = MigrationRun(
        app="a-web-app", database="a-database", command="migrate", commit=COMMIT, ask_id=ASK_ID
    )
    answer = migrate_answer_from(status, raw, run)
    assert (answer.answer, answer.refusal) == (Migrate.REFUSED, Refusal.COMMIT_NOT_ON_BRANCH)


def test_a_source_read_that_fails_couldnt_check_and_nothing_is_compared_or_runs(migrating):
    migrating.hosting.failing = True
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.code.compared == []
    nothing_ran(migrating)


def test_the_branch_checked_is_the_one_in_the_read_the_build_comes_from(migrating):
    source = migrating.hosting.sources["appuuida1"]
    moved = AppBranch(source.deployed_from.repository, "release/made-up")
    migrating.hosting.sources["appuuida1"] = replace(source, deployed_from=moved)
    assert migrating.ask(migrate_body())[0] == 200
    assert migrating.code.compared == [("made-up-owner/a-web", "release/made-up", COMMIT)]
    assert migrating.hosting.branches_read == []


def test_a_compare_that_fails_couldnt_check_and_nothing_runs(migrating):
    migrating.code.compare_failing = True
    assert migrating.ask(migrate_body())[0] == 503
    nothing_ran(migrating)
