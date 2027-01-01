"""Rule 25, for the images of the apps the landlord builds: each is named in a log line before it's
removed, and only one that nothing uses, past an app's newest few, ever is."""

import threading

import pytest

from sds.landlord.app_images import BUILT_AT_LABEL, IMAGE_LABEL, KEPT_IMAGES, reap_app_images
from sds.landlord.launches import CLIENT_LABEL, COMMIT_LABEL
from sds.landlord.reaper import reap_every
from sds.landlord.vendors import AppSettings, NewRun
from tests.landlord.app_images.conftest import commit_of
from tests.landlord.conftest import log_lines

MORE = 2


@pytest.fixture
def many(built):
    """The app, deployed once for each of two commits more than are kept, a second apart."""
    for number in range(KEPT_IMAGES + MORE):
        assert built.deploy(commit_of(number)) == 202
        built.launches.now.move(1)
    built.docker.removed.clear()
    return built


def reaped(many):
    return [each.rpartition(":")[2] for each in reap_app_images(many.launches, many.hosting)]


def test_rule_25_the_older_images_are_removed_each_named_first(many, capsys):
    said, asked = [], []
    remove_image = many.docker.remove_image

    def removing(image, **given):
        said.append(any(image == line["name"] for line in log_lines(capsys.readouterr())))
        asked.append(given)
        remove_image(image, **given)

    many.docker.remove_image = removing
    assert sorted(reaped(many)) == [commit_of(0), commit_of(1)]
    assert said == [True, True]
    # So Docker itself refuses one that a container began to use meanwhile.
    assert asked == [{"used": False}] * 2
    assert many.docker.images == {
        many.own.image(commit_of(n)) for n in range(MORE, KEPT_IMAGES + MORE)
    }


def test_rule_25_every_pass_of_the_reaper_bounds_them(many):
    stop = threading.Event()
    stop.set()
    reap_every(many.launches, many.hosting, stop)
    assert len(many.docker.images) == KEPT_IMAGES


def test_rule_25_the_image_the_app_runs_is_left_and_never_said_to_be_removed(many, capsys):
    image = many.own.image(commit_of(0))
    many.runs(image)
    capsys.readouterr()
    assert reaped(many) == [commit_of(1)]
    assert image not in capsys.readouterr().out


def test_rule_25_the_image_a_migrations_container_is_made_from_is_left(many):
    image = many.own.image(commit_of(0))
    run = NewRun(image, ("true",), AppSettings({}), {}, "client-a-apps", 1, 1)
    many.docker.create_run("migration-made-up", run)
    assert reaped(many) == [commit_of(1)]


def test_rule_25_the_image_the_app_names_is_left(many):
    many.hosting.name_image(many.own.uuid, commit_of(0))
    assert reaped(many) == [commit_of(1)]


@pytest.mark.parametrize("live", ["the app's turn", "the client's turn", "a migration"])
def test_rule_25_nothing_is_removed_while_an_ask_is_live(many, live):
    if live == "a migration":
        many.launches.migrating["migration-x"] = ("client-a", 1, 1)
        assert reaped(many) == []
        return
    lock = f"image {many.own.build}" if live == "the app's turn" else "client client-a"
    with many.launches.lock(lock):
        assert reaped(many) == []


@pytest.mark.parametrize("unread", ["the image the app names", "whether one is used"])
def test_rule_25_nothing_is_removed_when_its_use_cant_be_read(many, unread):
    if unread == "the image the app names":
        many.hosting.named.clear()
    else:
        many.docker.failing.add("is_image_used")
    assert reaped(many) == []
    assert len(many.docker.images) == KEPT_IMAGES + MORE


def test_rule_25_an_image_thats_only_labelled_as_an_apps_is_left(many):
    labels = {
        IMAGE_LABEL: many.own.build,
        CLIENT_LABEL: "client-a",
        COMMIT_LABEL: commit_of(0),
        BUILT_AT_LABEL: "2020-01-01T00:00:00+00:00",
    }
    many.docker.images.add("someone-elses:1")
    many.docker.image_labels["someone-elses:1"] = labels
    assert "1" not in reaped(many)
    assert "someone-elses:1" in many.docker.images


def test_rule_25_an_image_that_doesnt_say_when_it_was_built_is_left(many):
    image = many.own.image(commit_of(0))
    del many.docker.image_labels[image][BUILT_AT_LABEL]
    assert commit_of(0) not in reaped(many)
