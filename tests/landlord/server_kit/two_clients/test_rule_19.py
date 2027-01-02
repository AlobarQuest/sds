"""Rule 19: a member's app can't reach an instance. For each of two clients on one server, on what
the kit and the landlord themselves create: an app's network holds neither client's instance, Change
Manager, or record, nor the landlord, nor the other client's apps, and none of those has a published
port. It holds again after each part a deploy replaces is deployed again.

This shows which networks each container is put on, and what's asked of Coolify. It can't show that
the server's real network refuses a connection: "Try the addresses a client can't reach" in
`docs/operations/proofs.md` is how that's tried on a server."""

import json
import re
import tomllib
from base64 import b64decode
from dataclasses import asdict

import pytest
from kit import HeldToken
from kit_derived import Names

from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH
from sds.identity_and_secrets.landlord_create_change_manager import CREATE_CHANGE_MANAGER_PATH
from sds.identity_and_secrets.landlord_create_database import CREATE_DATABASE_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.coolify import Coolify
from sds.landlord.coolify_labels import APP_LABEL
from sds.landlord.docker_moving import HEALTHY
from sds.landlord.settings import MigrationSettings
from sds.landlord.vendors import Container
from tests.landlord.conftest import (
    COMMIT,
    FakeCode,
    FakeDocker,
    FakeTokens,
    fake_launches,
    made_up_credential,
    running_landlord,
    write_hashes,
)
from tests.landlord.migrate.conftest import DOCKERFILE
from tests.landlord.move_build.conftest import application
from tests.landlord.server_kit.conftest import CLIENTS_FILE, PROXY, SECRETS

LIMITS = {"cpu_millicores": 50, "memory_mib": 64}
APP, DATABASE = "made-up-app", "made-up-database"
# What a build of the app takes of the client's share, and its time limit.
BUILDS = MigrationSettings(cpu_millicores=50, memory_mib=64, seconds=60)
# What Coolify takes to publish a resource's port on the server, or to put it on more networks.
PUBLISHES = ("ports_mappings", "public_port", "is_public", "connect_to_docker_network")
DOCKERS_OPTIONS = re.compile(r"(?:^|\s)(?:-[pP]|--(?:publish|publish-all|net|network)\b)")
COMPOSES_KEYS = re.compile(r"^\s*(?:ports|networks|network_mode):", re.M)


class ForTheLandlord:
    """A world's made-up Coolify, as the landlord asks it: it also says its own version, how an app
    is set, and that no deployment of it is under way."""

    def __init__(self, coolify):
        self.coolify = coolify

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        path = url.partition("/api/v1")[2]
        uuid = path.rpartition("/")[2]
        if path == "/version":
            return Reply(200, b"4.7.13")
        if path.startswith("/deployments/"):
            return Reply(200, b'{"deployments": []}')
        if method == "GET":
            plain = application(uuid, APP, (), build_pack="dockerimage")
            app = plain | self.coolify.resources[uuid]
            return Reply(200, json.dumps(app).encode())
        reply = self.coolify(method, url, headers, body, timeout, largest_body)
        # A pin is answered with the uuid alone.
        return Reply(200, json.dumps({"uuid": uuid}).encode()) if method == "PATCH" else reply


class ServersDocker(FakeDocker):
    """The fake Docker, which also lists the containers that the world's Coolify runs."""

    def __init__(self, root, world):
        super().__init__(root)
        self.world = world

    def containers(self, label):
        key, _, uuid = label.partition("=")
        if key == APP_LABEL:
            tag = self.world.coolify.resources[uuid]["docker_registry_image_tag"]
            # None before the first build, when nothing of the app runs either.
            built = next((i for image, i in self.image_ids.items() if image.endswith(tag)), "")
            self.hosted = {
                "c" * 64: Container(
                    name, {key: uuid}, running=True, id="c" * 64, image_id=built, health=HEALTHY
                )
                for name in self.world.server.boxes
                if name.startswith(f"{uuid}-")
            }
        return super().containers(label)


def landlord_creates(world, folder):
    """The landlord itself, on the list the kit gave it, creates an app and its database, deploys
    the app, and creates the Change Manager, in place of the one the kit's made-up landlord made."""
    name = world.kit.settings.name
    names = Names(name)
    [landlord] = world.server.named("landlord-")
    listed = world.server.boxes[landlord].files[CLIENTS_FILE][0]
    public_names = tomllib.loads(listed.decode())["clients"][name]["public_names"]
    [stands] = containers_of(world, names.change_manager)
    del world.server.boxes[stands], world.coolify.resources[stands.partition("-")[0]]
    folder.mkdir()
    (folder / "clients.toml").write_bytes(listed)
    credentials = {name: made_up_credential()}
    write_hashes(folder / "hashes.json", credentials)
    token = HeldToken(SecretValue(SECRETS["coolify_token"]))
    asks = Outbound(ForTheLandlord(world.coolify), sleep=lambda _: None)
    docker = ServersDocker(folder / "docker", world)
    docker.networks_ |= {
        each: (network.subnets[0], {}) for each, network in world.server.networks_.items()
    }
    code = FakeCode(files={"Dockerfile": ("100644", DOCKERFILE)})
    launches = fake_launches(folder, docker=docker, code=code)
    app = {
        "resource": APP,
        "repository": f"{name}-member",
        "branch": "main",
        "network": names.apps_network,
        "port": 3000,
        "domains": public_names["apps"],
    }
    database = {"resource": DATABASE, "network": names.apps_network}
    change_manager = {
        "resource": names.change_manager,
        "network": names.instance_network,
        "port": 8000,
        "domains": public_names["change_manager"],
    } | asdict(world.kit.settings.limits["change_manager"])
    with running_landlord(
        folder,
        FakeTokens(),
        Coolify(world.kit.settings.coolify["host"], token, asks),
        launches=launches,
        migrations=BUILDS,
        credentials=credentials,
    ) as running:
        for path, body, status in (
            (CREATE_APP_PATH, app | LIMITS, 200),
            (CREATE_DATABASE_PATH, database | LIMITS, 200),
            (DEPLOY_PATH, {"resource": APP, "commit": COMMIT}, 202),
            (CREATE_CHANGE_MANAGER_PATH, change_manager, 200),
        ):
            assert running.ask(path, body, client=name)[0] == status, path


def containers_of(world, resource):
    """The containers of the resource Coolify holds under the name `resource`."""
    [uuid] = world.held(resource)
    ours = (resource, uuid, f"landlord-{uuid}")
    return {n for n in world.server.boxes if n in ours or n.startswith(f"{uuid}-")}


def parts_of_sds(world):
    """Each of SDS's own containers, by its name."""
    names = Names(world.kit.settings.name)
    resources = (names.instance, names.change_manager, names.record, "sds-landlord")
    found = [containers_of(world, resource) for resource in resources]
    assert [len(each) for each in found] == [1] * len(resources)
    return frozenset().union(*found)


def assert_an_app_cant_reach_sds(world):
    boxes, apps = world.server.boxes, Names(world.kit.settings.name).apps_network
    members = containers_of(world, APP) | containers_of(world, DATABASE)
    assert len(members) == 2
    assert {name for name, box in boxes.items() if apps in box.networks} == members | {PROXY}
    assert all(boxes[name].networks == {apps} for name in members)
    assert all(boxes[name].networks for name in parts_of_sds(world))


def assert_no_client_is_on_anothers_networks(clients):
    for world, other in (clients, reversed(tuple(clients))):
        theirs = set(networks_of(other))
        [landlord] = containers_of(world, "sds-landlord")
        members = containers_of(world, APP) | containers_of(world, DATABASE)
        for name in (parts_of_sds(world) | members) - {landlord}:
            assert not world.server.boxes[name].networks & theirs, name
        shared = world.server.boxes[landlord].networks
        assert shared & theirs == {Names(other.kit.settings.name).landlord_network}


def networks_of(world):
    names = Names(world.kit.settings.name)
    return names.apps_network, names.instance_network, names.landlord_network


def published(world):
    """Each thing asked of Coolify that publishes a port, or picks a network of its own."""
    found = []
    for _, path, given in world.coolify.sent:
        compose = b64decode(given.get("docker_compose_raw", "")).decode()
        options = given.get("custom_docker_run_options", "")
        found += [(path, key) for key in PUBLISHES if given.get(key)]
        found += [(path, each) for each in DOCKERS_OPTIONS.findall(options)]
        found += [(path, each) for each in COMPOSES_KEYS.findall(compose)]
    return found


@pytest.fixture
def working(clients, tmp_path):
    """Both clients, each with an app, its database, and a Change Manager, all of the landlord's own
    making."""
    for world in clients:
        landlord_creates(world, tmp_path / f"{world.kit.settings.name}-landlord")
    return clients


def test_rule_19_an_apps_network_holds_no_part_of_sds_for_either_client(working):
    for world in working:
        assert_an_app_cant_reach_sds(world)
    assert_no_client_is_on_anothers_networks(working)


def test_rule_19_no_part_of_sds_has_a_published_port_for_either_client(working):
    for world in working:
        created = {path for how, path, _ in world.coolify.sent if how == "POST"}
        assert {"/services", "/databases/postgresql", "/applications/dockerimage"} <= created
        assert published(world) == []


def test_rule_19_it_holds_again_after_a_redeploy(working):
    for world in working:
        before = {name: box.id for name, box in world.server.boxes.items()}
        # A database's container isn't replaced by a deploy, so it's left as it is.
        names = Names(world.kit.settings.name)
        for name in (names.instance, names.change_manager, "sds-landlord", APP):
            world.redeploy(name)
        assert_an_app_cant_reach_sds(world)
        code, lines, _ = world.passes("--all")
        assert code == 0, lines
        assert_an_app_cant_reach_sds(world)
        assert_no_client_is_on_anothers_networks(working)
        code, lines, _ = world.run()
        assert code == 0, lines[-2:]
        assert_an_app_cant_reach_sds(world)
        assert_no_client_is_on_anothers_networks(working)
        ours = parts_of_sds(world) | containers_of(world, APP) | containers_of(world, DATABASE)
        kept = {name for name in ours if world.server.boxes[name].id == before.get(name)}
        assert kept == containers_of(world, DATABASE) | containers_of(world, names.record)
        assert published(world) == []
