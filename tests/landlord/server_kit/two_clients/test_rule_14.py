"""Rule 14: instances differ only in settings and secrets. Two clients' settings files with the same
images give, through the kit, the same containers, run the same way. With the second client's own
settings and secrets put back to the first's, nothing that the kit asked for or made differs."""

import json
import re
from base64 import b64decode

from tests.landlord.server_kit.conftest import SECRETS
from tests.landlord.server_kit.two_clients.conftest import CHANGES, MADE_UP, SHARED, THE_SECONDS

# What a run makes anew: the landlord's credential, its hash, and when it was made.
HASH = r'(?<=\\")[0-9a-f]{64}(?=\\")'
CREDENTIAL = r"sdsl_[\w-]{43}"
MADE_ANEW = re.compile(rf"{CREDENTIAL}|{HASH}|\d{{4}}-\d\d-\d\dT[\d:.+]+")
COMPOSE = "docker_compose_raw"
ENCODED = {COMPOSE, "custom_labels"}


def everything(world):
    """What the kit asked Coolify and the server for, and what stands after it."""
    server = world.server
    return {
        "asked of Coolify": [
            (how, path, {key: _plain(key, value) for key, value in given.items()})
            for how, path, given in world.coolify.sent
        ],
        "commands": server.commands,
        "run in containers": server.executed,
        "containers": {name: _container(box) for name, box in server.boxes.items()},
        "networks": {
            name: (each.labels, each.subnets, each.internal, each.ranges)
            for name, each in server.networks_.items()
        },
    }


def _plain(key, value):
    return b64decode(value).decode() if key in ENCODED else value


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
        "files": {
            path: (data.decode(), mode, owner) for path, (data, mode, owner) in box.files.items()
        },
    }


def as_text(found, world):
    text = json.dumps(found, indent=1, sort_keys=True).replace(str(world.kit.root), "")
    return MADE_ANEW.sub("made anew", text)


def undone(text):
    """`text` of the second client's, with each of its own settings and secrets the first's."""
    for old, new in CHANGES:
        text = text.replace(new, old)
    return text.replace(THE_SECONDS, MADE_UP)


def test_rule_14_two_clients_differ_only_in_their_settings_and_secrets(clients):
    first, second = (as_text(everything(world), world) for world in clients)

    assert first != second
    assert json.loads(undone(second)) == json.loads(first)


def test_rule_14_two_containers_with_each_others_limits_are_found(clients):
    limits = {
        (box.cpu_millicores, box.memory_mib): box for box in clients.second.server.boxes.values()
    }
    (one, a), (other, b) = list(limits.items())[:2]
    (a.cpu_millicores, a.memory_mib), (b.cpu_millicores, b.memory_mib) = other, one
    first, second = (as_text(everything(world), world) for world in clients)

    assert json.loads(undone(second)) != json.loads(first)


def test_rule_14_two_clients_run_the_same_images_by_the_same_compose_file(clients):
    images, composes = [], []
    for world in clients:
        images.append(sorted(box.image for box in world.server.boxes.values()))
        composes.append([given[COMPOSE] for _, _, given in world.coolify.sent if COMPOSE in given])

    assert images[0] == images[1] and len(images[0]) == 5
    assert composes[0] == composes[1] and len(composes[0]) == 1


def test_rule_14_each_client_holds_its_own_settings_and_secrets_and_none_of_the_others(clients):
    first, second = (
        as_text(everything(world), world).replace(SECRETS[SHARED], "") for world in clients
    )
    for old, new in (*CHANGES, (MADE_UP, THE_SECONDS)):
        assert old in first and new not in first, new
        assert new in second and old not in second, old
    # Every secret that's placed has the text that says whose it is.
    assert not any(each in first for each in SECRETS.values() if MADE_UP not in each)


def test_rule_14_each_client_has_a_landlord_credential_of_its_own(clients):
    first, second = (json.dumps(everything(world)["containers"]) for world in clients)
    for kind in (CREDENTIAL, HASH):
        [ones], [others] = set(re.findall(kind, first)), set(re.findall(kind, second))
        assert ones != others
