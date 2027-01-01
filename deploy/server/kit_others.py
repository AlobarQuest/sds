"""The other clients on the server. Each has a settings file of its own, and a run for one client
reads them all before it changes anything:

- What every client on a server shares, such as the landlord's image and its settings, is in each
  file and must be the same in all. The run names each setting that isn't, so the landlord never
  goes back and forth between two files.
- What belongs to another client is refused: its subnets and networks, its hosts, its repositories
  and apps, its Bitwarden projects, secrets, and buckets, and a container on its networks. The
  landlord alone is on each client's landlord network.

A client is on the server when its folder says where its settings file is, or a network's label or
the landlord's list names it. One whose settings file can't be found or read stops the run, since
nothing can be compared with it."""

from collections.abc import Mapping
from ipaddress import ip_network
from typing import Any, Final

from kit_clients import keep_place, places, settings_file
from kit_derived import landlords_own, planned_part, read_settings, whole_list
from kit_landlord import check_the_part, clients_on
from kit_networks import check_not_anothers
from kit_run import Kit, StopRun, couldnt_check, failed
from kit_settings import CLIENTS_SUBNETS, LANDLORD, READERS, KitSettings
from kit_timer import earlier_settings_file

from sds.checks.result import Answer, Result
from sds.instance.settings import SettingsRefusedError
from sds.landlord.client_list import good_clients
from sds.landlord.clients import ListError
from sds.landlord.network_labels import CLIENT_LABEL
from sds.landlord.vendors import VendorFailed

CHECK: Final = "clients on the server"
SHARED_SECRETS: Final = (
    "landlord_project",
    "coolify_token",
    "github_app_key",
    "landlord_heartbeat_address",
    "landlord_release_heartbeat_address",
)
OWN_SECRETS: Final = ("instance_token", "record_owner_password", "instance_heartbeat_address")
# The instance's settings that are its client's alone, beside each that names a secret. The first is
# who the login service's tokens for its Change Manager are for.
OWN_INSTANCE: Final = ("change_manager", "bitwarden_sds_project", "bitwarden_client_project")
A_SECRETS_ID: Final = "_secret"


def shared(settings: KitSettings) -> dict[str, object]:
    """Each setting that every client on the server shares, by its table and its key."""
    server = {key: settings.server[key] for key in READERS["server"] if key not in CLIENTS_SUBNETS}
    server["put_back_every"] = settings.put_back_every
    tables: dict[str, Mapping[str, Any]] = {
        "server": server,
        "images": {LANDLORD: settings.images[LANDLORD]},
        "limits": {LANDLORD: settings.limits[LANDLORD]},
        "coolify": {key: settings.coolify[key] for key in ("host", "server")},
        "secrets": {key: settings.secrets.get(key) for key in SHARED_SECRETS},
        "backups": {LANDLORD: settings.backups.get(LANDLORD)},
        LANDLORD: landlords_own(settings),
    }
    return {
        f"{table}.{key}": value for table, held in tables.items() for key, value in held.items()
    }


def owned(settings: KitSettings) -> dict[str, str]:
    """Each value that no two clients may both give, by its setting's table and key, apart from what
    the landlord's list holds."""
    names = [name for name in settings.instance if name.endswith(A_SECRETS_ID)]
    held = {f"secrets.{key}": settings.secrets.get(key) for key in OWN_SECRETS}
    held |= {f"instance.{name}": settings.instance.get(name) for name in (*OWN_INSTANCE, *names)}
    if (bucket := settings.backups.get("client")) is not None:
        held |= {f"backups.client.{key}": value for key, value in vars(bucket).items()}
    return {name: value for name, value in held.items() if value is not None}


def other_clients(kit: Kit) -> tuple[KitSettings, ...]:
    """Every other client's settings, once nothing on the server or in a file sets one client
    against another, or `StopRun`."""
    ours, server = kit.settings, kit.server
    listed = {name: clients_on(server, name, ours.name) for name in server.named("landlord-")}
    labels = [each.labels.get(CLIENT_LABEL) for each in server.every_network()]
    there = {name for name in labels if name}.union(places(kit.root), *listed.values())
    others = tuple(_settings_of(kit, name) for name in sorted(there - {ours.name}))
    for each in others:
        _compare(ours, each)
    _check_the_lists_things((ours, *others))
    _check_the_networks(kit)
    for name, clients in listed.items():
        # A client that's listed already is checked by the landlord when its part changes.
        if others and ours.name not in clients:
            check_the_part(kit, name, planned_part(ours))
    return others


def _settings_of(kit: Kit, name: str) -> KitSettings:
    try:
        place = places(kit.root).get(name)
        path = earlier_settings_file(kit.root) if place is None else settings_file(place)
    except OSError as error:
        why = type(error).__name__
        raise couldnt_check(f"where {name}'s settings file is couldn't be read: {why}") from None
    if path is None or not path.is_file():
        raise _unknown(name)
    try:
        found = read_settings(path)
    except SettingsRefusedError as refusal:
        raise failed(f"{name}'s settings file is refused: {'; '.join(refusal.problems)}") from None
    if found.name != name:
        raise _unknown(name)
    return found


def _unknown(name: str) -> StopRun:
    return couldnt_check(
        f"{name} is on this server, and its settings file isn't at a place the kit knows: run the"
        f" kit for {name} first, with its file where it is now"
    )


def _compare(ours: KitSettings, other: KitSettings) -> None:
    here, there = shared(ours), shared(other)
    if differs := [name for name in here if here[name] != there[name]]:
        raise failed(
            f"every client on a server shares these settings, and {other.name}'s file gives another"
            f" value: {', '.join(differs)}"
        )
    whose = {value: name for name, value in owned(other).items()}
    problems = [
        f"{name} is {other.name}'s {whose[value]}"
        for name, value in owned(ours).items()
        if value in whose
    ]
    problems += [
        f"server.{key} overlaps {other.name}'s server.{theirs}"
        for key in CLIENTS_SUBNETS
        for theirs in CLIENTS_SUBNETS
        if ours.server[key].overlaps(other.server[theirs])
    ]
    if problems:
        raise failed("; ".join(problems))


def _check_the_lists_things(every: tuple[KitSettings, ...]) -> None:
    """What the landlord's list holds each client to, by the landlord's own reader, before any of it
    is made."""
    listed = whole_list({each.name: planned_part(each) for each in every})
    try:
        good_clients(listed.encode(), {}, every[0].server["served_here"])
    except ListError as error:
        raise failed(str(error)) from None


def _check_the_networks(kit: Kit) -> None:
    ours, names = kit.settings, kit.names
    own = (names.apps_network, names.instance_network, names.landlord_network)
    standing = kit.server.every_network()
    for each in standing:
        if each.labels.get(CLIENT_LABEL) in (None, ours.name):
            continue
        subnets = [ip_network(subnet, strict=False) for subnet in each.subnets]
        taken = [
            key for key in CLIENTS_SUBNETS if any(ours.server[key].overlaps(s) for s in subnets)
        ]
        if each.name in own or taken:
            what = ", ".join(f"server.{key}" for key in taken) or "one of this client's names"
            raise failed(f"{each.name}, another client's network, has {what}")
    landlords = set(kit.server.named("landlord-"))
    joined = [kit.server.attached(each.name) for each in standing if each.name in own]
    for name in sorted({names.instance, *landlords}.union(*joined) - {ours.server["proxy"]}):
        if (found := kit.server.details(name)) is not None:
            check_not_anothers(kit, found.networks, name, is_the_landlord=name in landlords)


def follow_the_file(kit: Kit) -> bool:
    """The kit's step for a client whose file isn't where it was: keeps where it is now, before the
    others' are read. Were two moved at once, each run would else stop at the other's."""
    place = places(kit.root).get(kit.settings.name)
    try:
        is_moved = place is not None and not settings_file(place).is_file()
    except OSError as error:
        why = type(error).__name__
        raise couldnt_check(f"where the settings file was couldn't be read: {why}") from None
    return is_moved and keep_the_places(kit)


def clients_on_the_server(kit: Kit) -> bool:
    """The kit's step, before anything is changed."""
    kit.others = other_clients(kit)
    return False


def clients_check(kit: Kit) -> Result:
    try:
        other_clients(kit)
    except StopRun as stop:
        # Not swallowed: it's the check's answer, with the reason. So is the next.
        return Result(CHECK, stop.answer, stop.reason)
    except VendorFailed as error:
        return Result(CHECK, Answer.COULDNT_CHECK, str(error))
    return Result(CHECK, Answer.PASSED)


def keep_the_places(kit: Kit) -> bool:
    """The kit's step: where each client's settings file is. An earlier kit kept it in the put-back
    pass's service alone, which is written anew, so the others' are kept here too."""
    try:
        # Each is kept, so not `any` over a generator, which stops at the first.
        return any([keep_place(kit.root, each) for each in (kit.settings, *kit.others)])
    except OSError as error:
        why = type(error).__name__
        raise failed(f"where a settings file is couldn't be kept: {why}") from None
