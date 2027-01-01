"""Rule 27, for an app the landlord builds: a deploy is started only when the app's running
containers have the id of the image built from the commit it names."""

from sds.landlord.vendors import Container
from tests.landlord.conftest import COMMIT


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
