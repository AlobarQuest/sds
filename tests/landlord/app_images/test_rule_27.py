"""Rule 27, for an app the landlord builds: a deploy is started only when the app's running
containers have the id of the image built from the commit it names."""

import pytest

from sds.landlord.vendors import Container
from tests.landlord.conftest import COMMIT, OTHER_COMMIT, log_lines


def test_rule_27_an_older_container_beside_the_new_one_isnt_started_yet(built):
    def starts(app, image):
        built.runs(image)
        [(name, new)] = built.docker.hosted.items()
        older = Container(**{**vars(new), "id": "0" * 64, "image_id": "sha256:older"})
        built.docker.hosted = {name: new, older.id: older}

    built.hosting.starts = starts
    assert built.deploy() == 503


def test_rule_27_a_stopped_container_of_the_image_isnt_the_app_running(built):
    def starts(app, image):
        built.runs(image)
        [(name, new)] = built.docker.hosted.items()
        built.docker.hosted = {name: Container(**{**vars(new), "running": False})}

    built.hosting.starts = starts
    assert built.deploy() == 503


def test_rule_27_the_tag_of_the_commit_with_another_image_under_it_is_deployed_again(built):
    assert built.deploy() == 202
    built.runs(built.own.image(COMMIT), "sha256:" + "e" * 64)
    built.hosting.changes.clear()
    assert built.deploy() == 202
    assert [change[0] for change in built.hosting.changes] == ["name", "start"]


@pytest.mark.parametrize("has_run", [True, False])
def test_rule_27_another_image_name_in_the_hosting_changes_and_starts_nothing(
    built, has_run, capfd
):
    """Coolify would start whatever it names, with the app's own settings."""
    if has_run:
        assert built.deploy() == 202
    built.hosting.starts = lambda app, image: built.runs(image, "sha256:" + "f" * 64)
    built.hosting.named[built.own.uuid] = f"registry.example.test/another:{COMMIT}"
    built.hosting.changes.clear()
    built.docker.builds.clear()
    assert built.deploy(OTHER_COMMIT) == 503
    assert built.docker.builds == [] and built.hosting.changes == []
    assert "names another image" in log_lines(capfd.readouterr())[-1]["reason"]


def test_rule_27_an_image_name_changed_during_the_build_is_never_started(built):
    build_image, uuid = built.docker.build_image, built.own.uuid

    def changed_meanwhile(*given, **limits):
        build_image(*given, **limits)
        built.hosting.named[uuid] = "registry.example.test/another:made-up"

    built.docker.build_image = changed_meanwhile
    built.hosting.starts = lambda app, image: built.runs(image, "sha256:" + "f" * 64)
    assert built.deploy() == 503
    assert ("start", uuid) not in built.hosting.changes


def test_rule_27_an_image_read_back_otherwise_than_it_was_named_is_never_started(built):
    name_image, uuid = built.hosting.name_image, built.own.uuid

    def named_otherwise(app, commit):
        name_image(app, commit)
        built.hosting.named[app] = f"registry.example.test/another:{commit}"

    built.hosting.name_image = named_otherwise
    assert built.deploy() == 503
    assert ("start", uuid) not in built.hosting.changes


def test_rule_27_a_container_that_goes_while_its_looked_at_isnt_the_app_running(built):
    containers = built.docker.containers

    def goes_once_listed(label):
        found = containers(label)
        built.docker.hosted = {}
        return found

    def starts(app, image):
        built.runs(image)
        built.docker.containers = goes_once_listed

    built.hosting.starts = starts
    assert built.deploy() == 503
