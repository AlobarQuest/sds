"""Rule 33, the kit's part: every image it runs is pinned by its digest, and what stands runs it."""

import tomllib

import pytest
from kit_settings import PARTS, READERS

from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from tests.landlord.server_kit.conftest import EXAMPLE, KIT, PROXY
from tests.landlord.server_kit.test_rule_20 import refused

IMAGES = tomllib.loads(EXAMPLE.read_text())["images"]


@pytest.mark.parametrize("which", sorted(READERS["images"]))
def test_rule_33_an_image_not_pinned_by_its_digest_is_refused_by_name(changed_settings, which):
    name = IMAGES[which].partition("@")[0]
    for given in (f"{name}:latest", f"{name}:1.2.3", name):
        [problem] = refused(changed_settings((f'"{IMAGES[which]}"', f'"{given}"')))
        assert problem.startswith(f"images.{which}:")


def test_rule_33_every_container_the_kit_makes_runs_its_pinned_image(world):
    assert world.run()[0] == 0
    images = {box.image for name, box in world.server.boxes.items() if name != PROXY}
    assert images == {IMAGES[part] for part in PARTS}
    assert all(is_a_pinned_image(image) for image in images)
    [migrate] = [c for c, _ in world.server.commands if c[:2] == ["docker", "run"]]
    assert IMAGES["instance"] in migrate


def test_rule_33_no_file_of_the_kit_names_an_image_by_a_tag():
    for path in KIT.iterdir():
        if path.is_file():
            assert ":latest" not in path.read_text(), path.name


@pytest.mark.parametrize("part", ["landlord", "record", "instance", "change-manager"])
def test_rule_33_a_standing_container_of_another_image_is_failed_and_left(world, part):
    world.run()
    boxes = world.server.boxes
    pinned = IMAGES[part.replace("-", "_")]
    [name] = [name for name, box in boxes.items() if box.image == pinned]
    boxes[name].image = "registry.example.test/other@sha256:" + "9" * 64
    code, lines, changes = world.run()
    assert (code, changes) == (1, [])
    assert "another image" in lines[-2]["reason"]
