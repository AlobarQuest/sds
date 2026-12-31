"""Rule 14: instances differ only in settings and secrets. Two clients on one server, whose settings
files pin the same images, get the same containers from the kit, run the same way. With the second
client's own settings and secrets put back to the first's, nothing that the kit asked for or made
for it differs. What the two share, the landlord and the firewall, is looked at apart."""

import json
import re
import tomllib
from base64 import b64decode

from kit_derived import Names

from tests.landlord.server_kit.conftest import CLIENTS_FILE, SECRETS
from tests.landlord.server_kit.two_clients.conftest import (
    CHANGES,
    FIRSTS_ID,
    INSTANCES_BEAT,
    MADE_UP,
    SHARED,
    SHARED_IDS,
    THE_SECONDS,
)

# What a run makes anew: a credential, its hash, when it was made, and which deploy it was.
HASH = r'(?<=\\")[0-9a-f]{64}(?=\\")'
CREDENTIAL = r"sdsl_[\w-]{43}"
MADE_ANEW = re.compile(rf"{CREDENTIAL}|{HASH}|\d{{4}}-\d\d-\d\dT[\d:.+]+|20261222T\d{{6}}")
COMPOSE = "docker_compose_raw"
ENCODED = {COMPOSE, "custom_labels"}


def everything(world):
    """What the kit asked Coolify for the client and what stands of the client's own on the server,
    with its part of what the landlord holds."""
    server, coolify, names = world.server, world.coolify, Names(world.kit.settings.name)
    project = coolify.projects[names.project]
    ours = {u: r["name"] for u, r in coolify.resources.items() if r["project_uuid"] == project}
    asked = [
        (how, path, {key: _plain(key, value) for key, value in given.items()})
        for how, path, given in coolify.sent
        if how != "GET" and (given.get("project_uuid") == project or set(path.split("/")) & {*ours})
    ]
    found = {
        "asked of Coolify": asked,
        "containers": {
            name: _container(box)
            for name, box in server.boxes.items()
            if name in ours.values() or name.partition("-")[0] in ours
        },
        "networks": {
            name: (each.labels, each.subnets, each.internal, each.ranges)
            for name, each in server.networks_.items()
            if each.labels.get("sds.client") == world.kit.settings.name
        },
        "the landlord's": _landlords_part(world),
    }
    text = json.dumps(found, indent=1, sort_keys=True).replace(str(world.kit.root), "")
    for uuid, name in {**ours, project: "its project"}.items():
        text = re.sub(rf"\b{uuid}\b", name, text)
    return MADE_ANEW.sub("made anew", text)


def _landlords_part(world):
    """The client's part of the landlord's list, and each other file there that names the client."""
    client, files = world.kit.settings.name, _landlord(world).files
    return {
        "listed": tomllib.loads(files[CLIENTS_FILE][0].decode())["clients"][client],
        "files": {path: _file(held) for path, held in files.items() if client in path},
    }


def _landlord(world):
    [name] = world.server.named("landlord-")
    return world.server.boxes[name]


def _plain(key, value):
    return b64decode(value).decode() if key in ENCODED else value


def _file(held):
    data, mode, owner = held
    return data.decode(), mode, owner


def _unordered(held):
    """What has no order, as keys: a client's own name can change where one sorts."""
    return dict.fromkeys(map(str, held), "")


def _container(box):
    return {
        "image": box.image,
        "limits": (box.cpu_millicores, box.memory_mib),
        "networks": _unordered(box.networks),
        "addresses": {name: str(address) for name, address in sorted(box.addresses.items())},
        "environment": box.environment,
        "hosts": _unordered(box.hosts),
        "mounts": _unordered(box.mounts),
        "least access": box.least_access,
        "files": {path: _file(held) for path, held in box.files.items()},
    }


def undone(text):
    """`text` of the second client's, with each of its own settings and secrets the first's."""
    for old, new in (*CHANGES, INSTANCES_BEAT):
        text = text.replace(new, old)
    return text.replace(THE_SECONDS, MADE_UP)


def test_rule_14_two_clients_differ_only_in_their_settings_and_secrets(clients):
    first, second = map(everything, clients)

    assert first != second
    assert json.loads(undone(second)) == json.loads(first)


def test_rule_14_two_containers_with_each_others_limits_are_found(clients):
    names = Names(clients.second.kit.settings.name)
    [record] = clients.second.held(names.record)
    a, b = (clients.server.boxes[each] for each in (names.instance, record))
    assert (a.cpu_millicores, a.memory_mib) != (b.cpu_millicores, b.memory_mib)
    a.cpu_millicores, b.cpu_millicores = b.cpu_millicores, a.cpu_millicores
    a.memory_mib, b.memory_mib = b.memory_mib, a.memory_mib
    first, second = map(everything, clients)

    assert json.loads(undone(second)) != json.loads(first)


def test_rule_14_two_clients_run_the_same_images_and_share_one_landlord(clients):
    first, second = (
        sorted(box["image"] for box in json.loads(everything(world))["containers"].values())
        for world in clients
    )
    assert first == second and len(first) == 3
    composes = [given for _, _, given in clients.first.coolify.sent if COMPOSE in given]
    assert len(composes) == len(clients.server.named("landlord-")) == 1


def test_rule_14_each_client_holds_its_own_settings_and_secrets_and_none_of_the_others(clients):
    first, second = map(everything, clients)
    for end in SHARED_IDS:
        shared = f"{FIRSTS_ID}{end:0>12}"
        first, second = first.replace(shared, ""), second.replace(shared, "")
    for old, new in (*CHANGES, INSTANCES_BEAT, (MADE_UP, THE_SECONDS)):
        assert new not in first and old not in second, (old, new)
        assert (old in first) == (new in second), (old, new)
    assert MADE_UP in first and THE_SECONDS in second
    assert not any(SECRETS[each] in text for each in SHARED for text in (first, second))


def test_rule_14_each_client_has_a_landlord_credential_of_its_own(clients):
    place = "/run/sds/landlord-credential"
    boxes = [clients.server.boxes[Names(w.kit.settings.name).instance] for w in clients]
    first, second = (box.files[place][0] for box in boxes)
    assert first != second
    assert all(re.fullmatch(CREDENTIAL, each.decode().strip()) for each in (first, second))
