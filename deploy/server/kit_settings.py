"""The server's settings file, read whole and checked before the kit does anything (rule 20): every
bad or missing setting is named, by its table and its key, and none is named with its value.

The file is TOML, one for each client on a server, kept outside this repository.
`server.example.toml` beside this file shows its shape and says what each setting is. It holds no
secret: `[secrets]` holds Bitwarden IDs, and where a person places the kit's own Bitwarden token.

`[instance]`, `[change_manager]`, and `[landlord]` hold those three parts' own settings, by the
names the parts declare. What the kit works out itself (`kit_derived`), such as a container's name,
is refused there, so no fact is given twice. The probe's image is read from the base images' one
home (`sds.checks.base_images`). Each part's settings are read here with the part's own
reader, so what a part would refuse at its start is refused before anything is made. The two hosts
that Coolify names when it makes them stand in as `NOT_YET` for that check.

`[backups.client]` and `[backups.landlord]` are optional (`kit_backups`), and so are the settings in
`OPTIONAL_READERS`.

The limits on SDS's containers for the client, with one of Make's launches, must fit the client's
share of the server (D-155), or `share` is refused.
"""

import re
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network, ip_address, ip_network
from pathlib import Path
from typing import Any, Final

from kit_backups import BackupPlace, read_backups

from sds.checks.base_images import PYTHON, BaseImagesError, read_base_images
from sds.identity_and_secrets.landlord_create_reply import checked_domains
from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.identity_and_secrets.outbound import HOST
from sds.identity_and_secrets.uuids import UUID_HEX
from sds.instance.settings import SettingsRefusedError
from sds.landlord.clients import SHARE_KEYS, Share
from sds.landlord.launch_network import SUBNET_PREFIX

# The client's name starts each of its resources' names, the longest `<client>-change-manager`, and
# a private host's name starts with a letter. The landlord's containers start with `landlord-`, and
# its project in Coolify is `sds-landlord`, so no client's name takes either.
CLIENT_NAME: Final = re.compile(r"(?!landlord(?:-|$))[a-z](?:[a-z0-9-]{0,46}[a-z0-9])?")
LARGEST_PORT: Final = 65535
# The seconds between two put-back passes, when the file doesn't say, and the most and least it may.
PUT_BACK_EVERY: Final = 60
PUT_BACK_RANGE: Final = range(30, 901)
# SDS's containers for one client, each with its own limits.
LANDLORD: Final = "landlord"
RECORD: Final = "record"
INSTANCE: Final = "instance"
CHANGE_MANAGER: Final = "change_manager"
PROBE: Final = "probe"
PARTS: Final = (LANDLORD, RECORD, INSTANCE, CHANGE_MANAGER)
# The subnets of one client's networks, and the one its server's launches share.
CLIENTS_SUBNETS: Final = ("apps_subnet", "instance_subnet", "landlord_subnet")
SUBNETS: Final = (*CLIENTS_SUBNETS, "launch_subnet")
LAUNCH_LIMITS: Final = ("make_launch_cpu_millicores", "make_launch_memory_mib")

REPOSITORY: Final = Path(__file__).parents[2]

type Read = Callable[[object], object | None]


def _matches(pattern: re.Pattern[str]) -> Read:
    return lambda given: given if isinstance(given, str) and pattern.fullmatch(given) else None


def _network(given: object) -> IPv4Network | None:
    try:
        network = ip_network(given) if isinstance(given, str) and "/" in given else None
    except ValueError:
        # Not swallowed: a network of another shape is a bad setting, which None says.
        return None
    if not isinstance(network, IPv4Network) or not network.is_private:
        return None
    return network if network.prefixlen <= SUBNET_PREFIX else None


def _address(given: object) -> IPv4Address | None:
    try:
        address = ip_address(given) if isinstance(given, str) else None
    except ValueError:
        # Not swallowed: an address of another shape is a bad setting, which None says.
        return None
    return address if isinstance(address, IPv4Address) else None


def _port(given: object) -> int | None:
    return given if type(given) is int and 1 <= given <= LARGEST_PORT else None


def _put_back_every(given: object) -> int | None:
    return given if type(given) is int and given in PUT_BACK_RANGE else None


def _image(given: object) -> str | None:
    return given if isinstance(given, str) and is_a_pinned_image(given) else None


def _placed_at(given: object) -> Path | None:
    return Path(given) if isinstance(given, str) and Path(given).is_absolute() else None


def _hosts(given: object) -> tuple[str, ...] | None:
    if given == []:
        return ()
    try:
        return checked_domains(given)
    except ValueError:
        # Not swallowed: a list of another shape is a bad setting, which None says.
        return None


def _texts(given: object) -> tuple[str, ...] | None:
    if not isinstance(given, list) or not all(isinstance(each, str) for each in given):
        return None
    return tuple(given)


def _table(given: object) -> dict[str, Any] | None:
    return given if isinstance(given, dict) else None


_NAME: Final = _matches(RESOURCE_NAME)
_ID: Final = _matches(UUID_HEX)
# Each table's settings, and what reads each: None for one of another shape.
READERS: Final[Mapping[str, Mapping[str, Read]]] = {
    "client": {
        "name": _matches(CLIENT_NAME),
        "app_hosts": _hosts,
        "repositories": _table,
        "apps": _table,
    },
    "server": {
        "reserved_range": _network,
        **dict.fromkeys(SUBNETS, _network),
        "address": _address,
        "probe_port": _port,
        "published_port": _port,
        "private_address": _address,
        "private_port": _port,
        "launch_dns": _texts,
        "served_here": _hosts,
        "proxy": _NAME,
    },
    "images": {part: _image for part in PARTS},
    "coolify": {"host": _matches(HOST), "server": _NAME, "github_app": _NAME},
    "secrets": {
        "kit_token_file": _placed_at,
        "landlord_project": _ID,
        "coolify_token": _ID,
        "github_app_key": _ID,
        "instance_token": _ID,
        "record_owner_password": _ID,
    },
}
# Each table's settings that may be left out. The secrets are the
# heartbeats' ping addresses, the landlord's two and the instance's.
OPTIONAL_READERS: Final[Mapping[str, Mapping[str, Read]]] = {
    "server": {"put_back_every": _put_back_every},
    "secrets": {
        "landlord_heartbeat_address": _ID,
        "landlord_release_heartbeat_address": _ID,
        "instance_heartbeat_address": _ID,
    },
}
# Where a person reads what the kit can't learn by itself, for a setting that's bad or missing.
WHERE_ITS_GIVEN: Final = dict.fromkeys(
    (f"images.{part}" for part in (LANDLORD, INSTANCE, CHANGE_MANAGER)),
    "; the job summary of the `Images` workflow's run for its commit gives it, with its digest",
)
# The tables whose settings a part's own reader reads.
PARTS_TABLES: Final = (LANDLORD, INSTANCE, CHANGE_MANAGER)
TABLES: Final = frozenset({*READERS, *PARTS_TABLES, "limits", "share", "backups"})


@dataclass(frozen=True)
class KitSettings:
    """The file's settings, by table. `images` holds each of `PARTS`' and `PROBE`'s, and `limits`
    each of `PARTS`' limits. `backups` holds the place for the client's backups and for the
    landlord's own copies, each only when it's given. `file` is where all of it was read."""

    file: Path
    client: Mapping[str, Any]
    server: Mapping[str, Any]
    images: Mapping[str, str]
    coolify: Mapping[str, str]
    secrets: Mapping[str, Any]
    limits: Mapping[str, Share]
    share: Share
    backups: Mapping[str, BackupPlace]
    landlord: Mapping[str, Any]
    instance: Mapping[str, Any]
    change_manager: Mapping[str, Any]

    @property
    def name(self) -> str:
        return self.client["name"]

    @property
    def put_back_every(self) -> int:
        return self.server.get("put_back_every", PUT_BACK_EVERY)


def read_file(path: Path) -> KitSettings:
    """The file's settings, each of its own shape and fitting the others, or `SettingsRefusedError`
    naming each that isn't. `kit_derived.read_settings` also reads each part's own."""
    try:
        given = tomllib.loads(path.read_text())
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise SettingsRefusedError(
            (f"the settings file can't be read: {type(error).__name__}",)
        ) from None
    problems = [f"{name}: nothing declares it" for name in given if name not in TABLES]
    tables = {name: _read(name, given.get(name), problems) for name in READERS}
    tables["images"] |= _probe(problems)
    limits = _limits(given.get("limits"), problems)
    share = _share("share", given.get("share"), problems)
    backups = read_backups(given.get("backups"), problems)
    own = {name: _table(given.get(name)) for name in PARTS_TABLES}
    problems += [f"{name}: it isn't a table" for name, table in own.items() if table is None]
    if problems or share is None:
        raise SettingsRefusedError(tuple(problems))
    settings = KitSettings(
        file=path.resolve(),
        limits=limits,
        share=share,
        backups=backups,
        **tables,
        **{name: table or {} for name, table in own.items()},
    )
    if problems := [
        *_misplaced_subnets(settings.server),
        *_no_proof(settings.server),
        *_over_the_share(settings),
    ]:
        raise SettingsRefusedError(tuple(problems))
    return settings


def _read(name: str, given: object, problems: list[str]) -> dict[str, Any]:
    table = _table(given)
    if table is None:
        problems.append(f"{name}: it isn't a table")
        return {}
    optional = OPTIONAL_READERS.get(name, {})
    readers = {**READERS[name], **{key: optional[key] for key in optional if key in table}}
    problems += [f"{name}.{key}: nothing declares it" for key in table if key not in readers]
    read = {key: reader(table.get(key)) for key, reader in readers.items()}
    problems += [
        f"{name}.{key}: it's {'of the wrong shape' if key in table else 'missing'}"
        f"{WHERE_ITS_GIVEN.get(f'{name}.{key}', '')}"
        for key, value in read.items()
        if value is None
    ]
    return read


def _probe(problems: list[str]) -> dict[str, str]:
    try:
        return {PROBE: read_base_images(REPOSITORY)[PYTHON].pinned}
    except BaseImagesError as error:
        # Not swallowed: the settings are refused with it.
        problems.append(f"images.{PROBE}: {error}")
    except KeyError:
        # Not swallowed, as above.
        problems.append(f"images.{PROBE}: the base images name no {PYTHON}")
    return {}


def _limits(given: object, problems: list[str]) -> dict[str, Share]:
    table = _table(given) or {}
    problems += [f"limits.{key}: nothing declares it" for key in table if key not in PARTS]
    read = {part: _share(f"limits.{part}", table.get(part), problems) for part in PARTS}
    return {part: limits for part, limits in read.items() if limits is not None}


def _share(name: str, given: object, problems: list[str]) -> Share | None:
    if (
        isinstance(given, dict)
        and set(given) == SHARE_KEYS
        and all(type(value) is int and value >= 1 for value in given.values())
    ):
        return Share(**given)
    problems.append(f"{name}: it isn't cpu_millicores and memory_mib, each a positive whole number")
    return None


def _misplaced_subnets(server: Mapping[str, Any]) -> list[str]:
    problems = [
        f"server.{key}: it isn't inside server.reserved_range"
        for key in SUBNETS
        if not server[key].subnet_of(server["reserved_range"])
    ]
    for number, key in enumerate(SUBNETS):
        problems += [
            f"server.{key}: it overlaps server.{before}"
            for before in SUBNETS[:number]
            if server[key].overlaps(server[before])
        ]
    return problems


def _no_proof(server: Mapping[str, Any]) -> list[str]:
    """Each target of the landlord's probe that shows no more than another one does."""
    problems = []
    if server["published_port"] == server["probe_port"]:
        problems.append("server.published_port: it's server.probe_port too")
    address = server["private_address"]
    if address == server["address"] or address in server["reserved_range"]:
        problems.append("server.private_address: it's the server's own, or in the reserved range")
    return problems


def total(settings: KitSettings) -> Share:
    """The limits of SDS's containers for the client, added up, with one of Make's launches."""
    cpu, memory = (settings.instance.get(key) for key in LAUNCH_LIMITS)
    limits = settings.limits.values()
    return Share(
        sum(each.cpu_millicores for each in limits) + (cpu if type(cpu) is int else 0),
        sum(each.memory_mib for each in limits) + (memory if type(memory) is int else 0),
    )


def _over_the_share(settings: KitSettings) -> list[str]:
    used, share = total(settings), settings.share
    over = used.cpu_millicores > share.cpu_millicores or used.memory_mib > share.memory_mib
    return ["share: SDS's containers and one launch don't fit it"] if over else []
