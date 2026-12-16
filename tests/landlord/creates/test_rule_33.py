"""Rule 33, the creates' part: Change Manager and a database are created only from the images the
landlord's list pins by their digests, never from a tag, and never from an image an ask names."""

import pytest

from tests.landlord.creates.conftest import (
    ASKS,
    CHANGE_MANAGER_IMAGE,
    POSTGRES_IMAGE,
    database_body,
)


def test_rule_33_each_is_created_from_the_listed_pinned_image(creating):
    for kind in ("change manager", "database"):
        path, body = ASKS[kind]
        assert creating.ask(path, body())[0] == 200
    images = [created.given[0] for created in creating.hosting.created]
    assert images == [CHANGE_MANAGER_IMAGE, POSTGRES_IMAGE]


@pytest.mark.parametrize("listed", [CHANGE_MANAGER_IMAGE, POSTGRES_IMAGE])
@pytest.mark.parametrize(
    "tag", ["registry.example.test/made-up/postgres:17", "made-up/change-manager:latest"]
)
def test_rule_33_a_list_that_gives_a_tag_creates_nothing(creating, listed, tag):
    text = creating.paths["clients"].read_text()
    creating.paths["clients"].write_text(text.replace(listed, tag))
    for path, body in ASKS.values():
        assert creating.ask(path, body()) == (503, b"")
    assert creating.hosting.created == []


def test_rule_33_an_ask_never_names_the_image(creating):
    other = "registry.example.test/made-up/other@sha256:" + "34" * 32
    assert creating.ask(ASKS["database"][0], database_body(image=other)) == (400, b"")
    assert creating.hosting.created == []
