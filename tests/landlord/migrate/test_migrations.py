"""The landlord's migrate ask (D-172, D-173): it fetches the merged commit itself, builds its image
from the member's own Dockerfile within the migration limits, runs the declared command once from
it with the app's own settings on the client's apps network, removes the container and the image
whatever happens, and answers done with the exit code alone."""

from sds.identity_and_secrets.landlord_migrate import MIGRATE_PATH
from sds.landlord.created import DATABASE, created_record
from sds.landlord.launches import CLIENT_LABEL, CPU_LABEL, KIND_MIGRATION, LABEL, MEMORY_LABEL
from sds.landlord.migrations import run_image, run_name
from sds.landlord.vendors import AppBranch, AppSettings, NewRun
from sds.modules.toolchain.npm_commands import MIGRATIONS
from tests.landlord.conftest import COMMIT, log_lines
from tests.landlord.migrate.conftest import (
    ASK_ID,
    DOCKERFILE,
    LIMITS,
    VALUE_MARK,
    done,
    files_in,
    migrate_body,
    migrating_landlord,
)

NAME = run_name("client-a", ASK_ID)
IMAGE = run_image(NAME, COMMIT)


def test_the_merged_commit_is_fetched_by_the_landlord_from_the_apps_own_repository(migrating):
    assert migrating.ask(migrate_body()) == (200, done())
    assert migrating.code.asked == [("made-up-owner/a-web", COMMIT)]


def test_the_image_is_built_from_the_apps_folder_and_dockerfile_within_the_limits(migrating):
    migrating.ask(migrate_body())
    [build] = migrating.docker.builds
    assert build["image"] == IMAGE and IMAGE.endswith(f":{COMMIT}")
    assert build["dockerfile"] == "Dockerfile"
    assert files_in(build["context"])["Dockerfile"] == DOCKERFILE
    assert "README.md" not in files_in(build["context"])
    assert (build["cpu_millicores"], build["memory_mib"], build["timeout"]) == (
        LIMITS.cpu_millicores,
        LIMITS.memory_mib,
        LIMITS.seconds,
    )


def test_the_declared_command_runs_once_from_the_image_on_the_clients_apps_network(migrating):
    migrating.ask(migrate_body())
    [(name, new)] = migrating.docker.created_runs
    assert name == NAME and migrating.docker.started_runs == [NAME]
    assert (new.image, new.command, new.network) == (IMAGE, MIGRATIONS["migrate"], "client-a-apps")
    assert (new.cpu_millicores, new.memory_mib) == (LIMITS.cpu_millicores, LIMITS.memory_mib)
    assert (new.labels[LABEL], new.labels[CLIENT_LABEL]) == (KIND_MIGRATION, "client-a")


def test_the_run_has_the_apps_own_settings_its_database_role_among_them(migrating):
    migrating.ask(migrate_body())
    [(_, new)] = migrating.docker.created_runs
    assert migrating.hosting.asked_settings == ["appuuida1"]
    assert new.environment == migrating.hosting.settings["appuuida1"]
    assert new.environment.values["DATABASE_URL"].startswith("postgres://app_role:")


def test_the_build_gets_no_setting_and_no_secret(migrating):
    migrating.ask(migrate_body())
    [build] = migrating.docker.builds
    assert set(build) == {
        "image",
        "context",
        "dockerfile",
        "cpu_millicores",
        "memory_mib",
        "timeout",
        "labels",
    }
    assert VALUE_MARK.encode() not in build["context"]
    assert not any(VALUE_MARK in value for value in build["labels"].values())


def test_a_run_that_exits_non_zero_is_done_with_its_exit_code(migrating):
    migrating.docker.run_exit = 3
    assert migrating.ask(migrate_body()) == (200, done(exit_code=3))


def test_the_container_and_the_image_are_removed_after_a_run(migrating):
    migrating.ask(migrate_body())
    assert migrating.docker.removed == [NAME, IMAGE]
    assert migrating.docker.containers_ == {} and migrating.docker.images == set()


def test_the_container_and_the_image_are_removed_after_a_run_that_failed(migrating):
    migrating.docker.failing.add("wait")
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.docker.removed == [NAME, IMAGE]


def test_the_image_is_removed_after_a_build_that_failed_and_nothing_runs(migrating):
    migrating.docker.failing.add("build_image")
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.docker.created_runs == [] and IMAGE in migrating.docker.removed


def test_a_remove_that_fails_is_logged_by_name_and_the_answer_stands(migrating, capsys):
    migrating.docker.failing.add("remove_image")
    assert migrating.ask(migrate_body()) == (200, done())
    failed = [
        line
        for line in log_lines(capsys.readouterr())
        if line["event"] == "a migration's image can't be removed"
    ]
    assert [line["name"] for line in failed] == [IMAGE]


def test_a_migration_that_would_pass_the_clients_share_is_couldnt_check(migrating):
    clients = migrating.running.paths["clients"]
    clients.write_text(
        clients.read_text().replace("cpu_millicores = 4000", "cpu_millicores = 999", 1)
    )
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.docker.builds == []


def test_a_run_left_from_before_a_restart_still_counts_against_the_clients_share(migrating):
    """The landlord's own count of its runs starts empty; the left run's labels still count."""
    labels = {LABEL: KIND_MIGRATION, CLIENT_LABEL: "client-a", CPU_LABEL: "3500", MEMORY_LABEL: "1"}
    earlier = run_name("client-a", "an-earlier-ask")
    left = NewRun(run_image(earlier, COMMIT), ("npm",), AppSettings({}), labels, "apps", 3500, 1)
    migrating.docker.images.add(left.image)
    migrating.docker.create_run(earlier, left)
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.docker.builds == []


def test_a_landlord_with_no_migration_limits_runs_nothing(tmp_path):
    served, _, code = migrating_landlord(tmp_path, migrations=None)
    with served as running:
        record = created_record("client-a", DATABASE, "dbuuida1", 1, 1)
        running.launches.journal.write_created("a-database", record)
        status, _ = running.ask(MIGRATE_PATH, migrate_body())
    assert status == 503 and code.asked == []


def test_an_apps_repository_not_on_the_clients_list_is_refused(migrating):
    migrating.hosting.branches["appuuida1"] = AppBranch("made-up-owner/b-web", "main")
    assert migrating.ask(migrate_body()) == (403, {"refused": "not_on_the_list"})
    assert migrating.code.asked == [] and migrating.docker.builds == []


def test_an_app_built_from_another_repository_than_the_one_checked_is_couldnt_check(migrating):
    migrating.hosting.sources["appuuida1"] = migrating.hosting.sources["appuuidb1"]
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.code.asked == [] and migrating.docker.builds == []
