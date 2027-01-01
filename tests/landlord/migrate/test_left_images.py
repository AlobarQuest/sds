"""A migration's image the landlord left with no run, as one built just before a restart and
before its container was made: the image pass of the reaper removes it, at start and on each
pass after, so long as no live run owns it. An image the landlord didn't label and name as a
migration's own is never touched."""

import threading
from typing import Any

from sds.landlord.launches import CLIENT_LABEL, COMMIT_LABEL, KIND_MIGRATION, LABEL
from sds.landlord.left_images import reap_left_images
from sds.landlord.migrations import run_image, run_name
from sds.landlord.reaper import reap_every
from sds.landlord.vendors import AppSettings, NewRun, VendorFailed
from tests.landlord.conftest import COMMIT, OTHER_COMMIT, FakeHosting, fake_launches
from tests.landlord.migrate.conftest import ASK_ID, MigratingDocker, migrate_body

NAME = run_name("client-a", "made-up-ask")
IMAGE = run_image(NAME, COMMIT)
OWN = {LABEL: KIND_MIGRATION, CLIENT_LABEL: "client-a", COMMIT_LABEL: COMMIT}


def built(docker, image=IMAGE, labels=OWN):
    """An image the landlord's build left, with `labels`."""
    docker.images.add(image)
    docker.image_labels[image] = dict(labels)


def landlords(tmp_path):
    docker = MigratingDocker(tmp_path / "docker")
    return docker, fake_launches(tmp_path, docker=docker)


def test_a_migrations_image_with_no_run_is_removed(tmp_path):
    docker, launches = landlords(tmp_path)
    built(docker)
    assert reap_left_images(launches) == [IMAGE]
    assert docker.images == set()


def test_the_reaper_removes_a_left_image_at_start(tmp_path):
    docker, launches = landlords(tmp_path)
    built(docker)
    stop = threading.Event()
    stop.set()
    hosting: Any = FakeHosting()
    reap_every(launches, hosting, stop)
    assert docker.removed == [IMAGE]


def test_an_image_whose_run_is_live_is_left(tmp_path):
    docker, launches = landlords(tmp_path)
    built(docker)
    launches.migrating[NAME] = ("client-a", 1000, 1024)
    assert reap_left_images(launches) == []
    assert docker.images == {IMAGE}


def test_an_image_whose_runs_container_stands_is_left_for_the_time_limit(tmp_path):
    docker, launches = landlords(tmp_path)
    built(docker)
    new = NewRun(IMAGE, ("npm", "run", "migrate"), AppSettings({}), OWN, "client-a-apps", 1, 1)
    docker.create_run(NAME, new)
    assert reap_left_images(launches) == []
    assert docker.images == {IMAGE}


def test_a_remove_that_fails_is_logged_by_name_and_the_pass_goes_on(tmp_path, capsys):
    docker, launches = landlords(tmp_path)
    built(docker)
    docker.failing.add("remove_image")
    assert reap_left_images(launches) == []
    assert f'"name": "{IMAGE}"' in capsys.readouterr().out


def test_a_runs_read_that_fails_is_logged_by_name_and_the_pass_goes_on(tmp_path, capsys):
    docker, launches = landlords(tmp_path)
    other = run_image(run_name("client-a", "made-up-other"), COMMIT)
    built(docker)
    built(docker, other)
    inspect = docker.inspect

    def failing_inspect(name):
        if name == NAME:
            raise VendorFailed("Docker answered 500 to GET /containers/json")
        return inspect(name)

    docker.inspect = failing_inspect
    assert reap_left_images(launches) == [other]
    assert f'"name": "{IMAGE}"' in capsys.readouterr().out


def test_the_migrate_asks_build_labels_its_image_as_the_landlords_own(migrating):
    assert migrating.ask(migrate_body())[0] == 200
    [build] = migrating.docker.builds
    image = run_image(run_name("client-a", ASK_ID), COMMIT)
    assert (build["image"], build["labels"]) == (image, OWN)


def test_images_not_labelled_and_named_as_a_migrations_own_are_never_touched(tmp_path):
    docker, launches = landlords(tmp_path)
    built(docker, "made-up/member-app:1", {})
    built(docker, f"made-up-image:{COMMIT}", OWN)
    built(docker, run_image("migration-not-the-landlords", COMMIT), OWN)
    built(docker, f"{NAME}:latest", OWN)
    built(docker, IMAGE, OWN | {LABEL: "launch"})
    built(docker, IMAGE.replace(COMMIT, OTHER_COMMIT), OWN)
    built(docker, run_image(run_name("client-b", "x"), COMMIT), {LABEL: KIND_MIGRATION})
    before = set(docker.images)
    assert reap_left_images(launches) == []
    assert docker.images == before
    assert docker.removed == []
