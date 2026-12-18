"""The reaper, for a migration's run the landlord left, by a restart: past its time limit, its
container and its image, tagged with its commit, are removed, each named in a log line first; a
container that only looks like one is left."""

from sds.landlord.launches import CLIENT_LABEL, COMMIT_LABEL, EXPIRES_LABEL, KIND_MIGRATION, LABEL
from sds.landlord.migrations import run_image, run_name
from sds.landlord.reaper import reap
from sds.landlord.vendors import AppSettings, NewRun
from tests.landlord.conftest import COMMIT, fake_launches
from tests.landlord.migrations.conftest import MigratingDocker

NAME = run_name("client-a", "made-up-ask")


def left(docker, name, expires="2026-12-15T20:05:00+00:00"):
    image = run_image(name, COMMIT)
    docker.images.add(image)
    labels = {
        LABEL: KIND_MIGRATION,
        CLIENT_LABEL: "client-a",
        COMMIT_LABEL: COMMIT,
        EXPIRES_LABEL: expires,
    }
    new = NewRun(image, ("npm", "run", "migrate"), AppSettings({}), labels, "client-a-apps", 1, 1)
    docker.create_run(name, new)


def test_a_migrations_run_past_its_time_limit_is_removed_with_its_image(tmp_path):
    docker = MigratingDocker(tmp_path / "docker")
    left(docker, NAME)
    launches = fake_launches(tmp_path, docker=docker)
    assert reap(launches) == []
    launches.now.move(301)
    assert reap(launches) == [NAME]
    assert docker.removed == [NAME, run_image(NAME, COMMIT)]


def test_a_container_named_otherwise_is_never_reaped_as_a_migration(tmp_path):
    docker = MigratingDocker(tmp_path / "docker")
    left(docker, "migration-not-the-landlords")
    launches = fake_launches(tmp_path, docker=docker)
    launches.now.move(3600)
    assert reap(launches) == []
    assert docker.removed == []
