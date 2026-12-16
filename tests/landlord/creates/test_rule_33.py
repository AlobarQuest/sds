"""Rule 33, the creates' part: Change Manager is created only from the image the landlord's list
pins by its digest, and a database only from an image the ask pins by its digest; a tag is never
used."""

import pytest

from tests.landlord.creates.conftest import ASKS, CHANGE_MANAGER_IMAGE, database_body


def test_rule_33_change_manager_is_created_from_the_listed_pinned_image(creating):
    path, body = ASKS["change manager"]
    assert creating.ask(path, body())[0] == 200
    assert creating.hosting.created[0].given[0] == CHANGE_MANAGER_IMAGE


@pytest.mark.parametrize(
    "image",
    ["registry.example.test/made-up/change-manager:1.0", "made-up/change-manager:latest"],
)
def test_rule_33_a_list_that_gives_change_manager_a_tag_creates_nothing(creating, image):
    text = creating.paths["clients"].read_text()
    creating.paths["clients"].write_text(text.replace(CHANGE_MANAGER_IMAGE, image))
    path, body = ASKS["change manager"]
    assert creating.ask(path, body()) == (503, b"")
    assert creating.hosting.created == []


@pytest.mark.parametrize("image", ["postgres:17", "postgres:latest", "postgres"])
def test_rule_33_a_database_from_a_tag_is_never_created(creating, image):
    assert creating.ask(ASKS["database"][0], database_body(image=image)) == (400, b"")
    assert creating.hosting.created == []
