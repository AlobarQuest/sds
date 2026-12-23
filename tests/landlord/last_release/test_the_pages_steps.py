"""The steps of `docs/operations/release-of-sds.md`, as the kit takes them on a made-up server: each
part moved to its new image in the page's order, and the way back."""

from dataclasses import replace

from tests.landlord.server_kit.conftest import world

__all__ = ["world"]

PARTS = ("landlord", "instance", "change_manager")


def digest_of(image):
    return image.rpartition(":")[2]


def give_images(world, images):
    """The settings file's images, but for the record's and the probe's."""
    settings = world.kit.settings
    world.kit = replace(world.kit, settings=replace(settings, images={**settings.images, **images}))


def give_coolify(world, name, image):
    """The page's PATCH of an application's image."""
    [app] = [each for each in world.coolify.resources.values() if each["name"] == name]
    app["docker_registry_image_tag"] = digest_of(image)


def standing(world):
    """The image of each part's one container."""
    boxes = world.server.boxes
    [landlord] = world.server.named("landlord-")
    images = {"landlord": boxes[landlord].image, "instance": boxes["testclient-instance"].image}
    name = digest_of(world.kit.settings.images["change_manager"])
    managers = [box.image for box in boxes.values() if digest_of(box.image) == name]
    return images | {"change_manager": managers[0] if len(managers) == 1 else None}


def remove_change_manager(world, images):
    [name] = [n for n, box in world.server.boxes.items() if box.image == images["change_manager"]]
    del world.server.boxes[name]


def move_the_instance(world, was, images):
    """The page's third step, once the instance's container is removed."""
    give_coolify(world, "testclient-instance", images["instance"])
    give_coolify(world, "testclient-change-manager", images["change_manager"])
    remove_change_manager(world, was)
    return world.run()


def test_a_release_moves_each_part_in_order_and_goes_back_one_step(world):
    assert world.run()[0] == 0
    assert world.person_says("stop") == 0
    last = {part: world.kit.settings.images[part] for part in PARTS}
    new = {
        part: f"{image.partition('@')[0]}@sha256:{number * 64}"
        for number, (part, image) in zip("789", last.items(), strict=True)
    }
    instance = world.server.boxes["testclient-instance"]

    # The landlord moves alone, and the run stops at the instance, which it leaves as it was.
    give_images(world, new)
    [landlord] = world.server.named("landlord-")
    del world.server.boxes[landlord]
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (1, "instance")
    assert "another image" in lines[-2]["reason"]
    assert world.server.boxes[landlord].image == new["landlord"]
    assert world.server.boxes["testclient-instance"] is instance
    assert (world.kit.root / "opt/sds/testclient/instance.settings.toml").is_file()

    # Then the instance and Change Manager. The Warden's stop goes with the new container.
    del world.server.boxes["testclient-instance"]
    code, lines, _ = move_the_instance(world, last, new)
    assert (code, lines[-1]["run"]) == (0, "done")
    assert standing(world) == new
    assert "wardens_stop.py clear" in lines[-1]["person"]

    # The way back leaves the landlord on the new release.
    back = last | {"landlord": new["landlord"]}
    give_images(world, back)
    del world.server.boxes["testclient-instance"]
    code, lines, _ = move_the_instance(world, new, back)
    assert (code, lines[-1]["run"]) == (0, "done")
    assert standing(world) == back


def test_an_instance_coolify_still_holds_the_last_image_of_is_given_no_secret(world):
    assert world.run()[0] == 0
    images = world.kit.settings.images
    give_images(world, {"instance": f"{images['instance'].partition('@')[0]}@sha256:{'8' * 64}"})
    del world.server.boxes["testclient-instance"]
    code, lines, _ = world.run()
    assert (code, lines[-1]["at"]) == (1, "instance")
    assert not any("/run/sds" in path for path in world.server.boxes["testclient-instance"].files)
