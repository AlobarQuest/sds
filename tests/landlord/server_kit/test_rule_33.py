"""Rule 33, the kit's part: every image it runs is pinned by its digest, and what stands runs it."""

import json
import tomllib

import kit_settings
import pytest
from kit_derived import landlords_environment, read_settings
from kit_settings import PARTS, READERS

from sds.checks.base_images import BASE_IMAGES, PYTHON, read_base_images
from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from sds.modules.toolchain.launch_image import NPM_LAUNCH_IMAGE
from tests.landlord.server_kit.conftest import EXAMPLE, KIT, PROXY
from tests.landlord.server_kit.test_rule_20 import refused

ROOT = KIT.parents[1]
IMAGES = tomllib.loads(EXAMPLE.read_text())["images"]


@pytest.mark.parametrize("which", sorted(READERS["images"]))
def test_rule_33_an_image_not_pinned_by_its_digest_is_refused_by_name(changed_settings, which):
    name = IMAGES[which].partition("@")[0]
    for given in (f"{name}:latest", f"{name}:1.2.3", name):
        [problem] = refused(changed_settings((f'"{IMAGES[which]}"', f'"{given}"')))
        assert problem.startswith(f"images.{which}:")
        assert ("`Images` workflow" in problem) is (which != "record")


def test_rule_33_an_sds_image_left_out_is_refused_saying_where_its_digest_is_given(
    changed_settings,
):
    [problem] = refused(changed_settings((f'landlord = "{IMAGES["landlord"]}"\n', "")))
    assert problem.startswith("images.landlord: it's missing") and "job summary" in problem


def test_rule_33_the_landlord_accepts_the_image_the_instances_launches_start_from_alone(
    changed_settings,
):
    given = landlords_environment(read_settings(EXAMPLE))["SDS_LANDLORD_LAUNCH_IMAGES"]
    assert json.loads(given) == [NPM_LAUNCH_IMAGE]
    line = 'SDS_LANDLORD_GITHUB_APP_ID = "1"\n'
    more = f"{line}SDS_LANDLORD_LAUNCH_IMAGES = '{given}'\n"
    [problem] = refused(changed_settings((line, more)))
    assert problem == "landlord.SDS_LANDLORD_LAUNCH_IMAGES: the kit gives it"


def test_rule_33_the_probe_runs_the_base_images_python_and_the_file_cant_give_another(
    changed_settings,
):
    pinned = read_base_images(ROOT)[PYTHON].pinned
    assert is_a_pinned_image(pinned)
    assert landlords_environment(read_settings(EXAMPLE))["SDS_LANDLORD_PROBE_IMAGE"] == pinned
    [problem] = refused(changed_settings(("[images]", f'[images]\nprobe = "{pinned}"')))
    assert problem == "images.probe: nothing declares it"


@pytest.mark.parametrize("home", [None, "FROM docker.io/library/python:3 AS python\n", ""])
def test_rule_33_with_no_pinned_python_in_the_home_the_settings_are_refused(
    tmp_path, monkeypatch, home
):
    if home is not None:
        (tmp_path / BASE_IMAGES).parent.mkdir(parents=True)
        (tmp_path / BASE_IMAGES).write_text(home)
    monkeypatch.setattr(kit_settings, "REPOSITORY", tmp_path)
    [problem] = refused(EXAMPLE)
    assert problem.startswith("images.probe: ")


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
