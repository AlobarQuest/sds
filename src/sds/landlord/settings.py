"""The landlord's settings, read once at start from its environment. Each names a value or where
one is; none holds a secret. The GitHub App's key and Coolify's token are files placed for the
process's user alone (D-168's shape), read at each ask.

- `SDS_LANDLORD_COMMIT`: the commit it was built from, 40 lowercase hex, a build argument.
- `SDS_LANDLORD_CLIENTS`: its list of each client's resources and public names (`clients`).
- `SDS_LANDLORD_CREDENTIAL_HASHES`: each client's credential hash (`credentials`).
- `SDS_LANDLORD_GITHUB_APP_ID`: the GitHub App's id.
- `SDS_LANDLORD_GITHUB_APP_KEY_FILE`: where the App's private key is placed.
- `SDS_LANDLORD_COOLIFY_HOST`: Coolify's host, reached over https.
- `SDS_LANDLORD_COOLIFY_TOKEN_FILE`: where Coolify's API token is placed.
- `SDS_LANDLORD_DOCKER_SOCKET`: the Unix socket of Docker's Engine API, mounted into its container.
- `SDS_LANDLORD_STATE`: the folder of its record of each launch (`journal`), which outlives it.
- `SDS_LANDLORD_LAUNCH_RANGE`: the launches' part of the reserved client range, a private IPv4
  network of at least `SUBNET_PREFIX` bits' hosts, that each launch's network is cut from (D-161).
- `SDS_LANDLORD_SERVER_ADDRESS`: the server's own IPv4 address, which the firewall's probe tries.
- `SDS_LANDLORD_PROBE_PORT` and `SDS_LANDLORD_PUBLISHED_PORT`: a port there that a process on the
  server itself answers on, and one Docker publishes. Each answers when the firewall lets it.
- `SDS_LANDLORD_PRIVATE_ADDRESS` and `SDS_LANDLORD_PRIVATE_PORT`: an address off the server in one
  of the ranges a launch is refused (`NOT_PUBLIC`, D-164), and a port that answers there.
- `SDS_LANDLORD_LAUNCH_DNS`: the DNS servers a launch asks, a JSON list of public IPv4 addresses:
  the server's own may be private, which a launch can't reach.
- `SDS_LANDLORD_PROBE_IMAGE`: the probe's image, with `python3`, pinned by its digest (rule 33).
- `SDS_LANDLORD_LAUNCH_IMAGES`: the images a launch may start from, a JSON list of at least one,
  each pinned by its digest (rule 33). A launch from any other is refused.
- `SDS_LANDLORD_SERVED_HERE`: the public names this server's proxy serves that SDS's own
  containers call, such as the login service's, a JSON list, empty when there's none
  (`client_names`). A client's list can't give one of them (`held_twice`).
- `SDS_LANDLORD_PROXY`: the shared proxy's container, which the landlord holds at its fixed address
  on each client's networks (`proxy_networks`), and off its landlord network (`proxy_off`);
  `DEFAULT_PROXY`, Coolify's own name for it, when unset.
- `SDS_LANDLORD_LOGS_LINES` and `SDS_LANDLORD_LOGS_BYTES`: its caps on one read of a container's
  logs (`LogsCaps`), each a whole number no more than the logs contract's own most; the
  `DEFAULT_LOGS_CAPS` when unset.
- `SDS_LANDLORD_READ_MIB`, `SDS_LANDLORD_READ_ENTRIES`, and `SDS_LANDLORD_READ_SECONDS`: its caps on
  one read-out of a launch's copy (`ReadCaps`): the MiB its files hold together, its entries, and
  the time it takes, each a whole number no more than the code's own most (`MOST_READ_CAPS`); the
  `DEFAULT_READ_CAPS` when unset.
- `SDS_LANDLORD_CHECK_SECONDS`: how often Docker and Coolify are each asked whether they reply.
- `SDS_LANDLORD_STALE_SECONDS`: the age past which their last answer couldn't check.
- `SDS_LANDLORD_REAPER_SECONDS`: the time within which the reaper must have finished a pass.
- `SDS_LANDLORD_DISK_FREE_MIB`: the free disk Docker's storage must have, in MiB.
- `SDS_LANDLORD_HEARTBEAT_SECONDS`: how often a heartbeat is sent. Each of these five is a whole
  number within the code's own range for it; its default when unset (`HEALTH_DEFAULTS`).
- `SDS_LANDLORD_HEARTBEAT_FILE`: where the heartbeat's address is placed (`heartbeat`), which may
  hold no file; `DEFAULT_HEARTBEAT_FILE` when unset.
- `SDS_LANDLORD_RELEASES_ADDRESS`: where the list of approved releases is read
  (`approved_releases`), an https address of a file on one branch at GitHub's host for raw files;
  this repository's own list on `main` when unset.
- `SDS_LANDLORD_RELEASE_LIMIT_SECONDS`: how long a part may run another release than the approved
  one before that's failed (`running_release`), a whole number within the code's own range; a day
  when unset.
- `SDS_LANDLORD_RELEASE_HEARTBEAT_FILE`: where that check's own heartbeat address is placed, which
  may hold no file; `DEFAULT_RELEASE_HEARTBEAT_FILE` when unset. Each of these three has its default
  when it's empty too, so a landlord whose service doesn't name it yet still starts.
- `SDS_LANDLORD_CREDENTIAL_AGE_DAYS`: the age, in whole days, from which a client's credential is
  raised (`credential_times`); the rotation age, 90 days, when unset or empty, and never more.
- `SDS_LANDLORD_R2_HOST` and `SDS_LANDLORD_BACKUP_BUCKETS`: R2's S3 host for the account,
  `<account id>.r2.cloudflarestorage.com`, and the buckets file (`backup_settings`), set together
  or not at all. Unset, no database is backed up: the backup ask is couldn't check.
- `SDS_LANDLORD_BACKUP_BYTES`, `SDS_LANDLORD_BACKUP_SECONDS`, and
  `SDS_LANDLORD_BACKUP_RETENTION_DAYS`: the cap on one dump's size, the time limit on one dump, and
  how long a backup is kept, each a whole number no more than the code's own most
  (`backup_settings`); its default there when unset.

- `SDS_LANDLORD_MIGRATION_CPU_MILLICORES`, `SDS_LANDLORD_MIGRATION_MEMORY_MIB`, and
  `SDS_LANDLORD_MIGRATION_SECONDS`: the CPU and memory limits on a member app's migration, each of
  its image's build and its run, which count against the client's share (D-155), and the time
  limit on each, each a whole number no more than the code's own most (`MOST_MIGRATION`), set
  together or not at all, with no default. Unset, no migration is run: the migrate ask is couldn't
  check.

A path is absolute. A setting missing or of the wrong shape raises `SettingError`, which names
each one and never its value; so does one of a group of settings set together set without the
others.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network, ip_address, ip_network
from pathlib import Path
from typing import Final

from sds.checks.json_object import list_from
from sds.checks.release_list import RELEASE_LIST
from sds.checks.word_list import COMMIT
from sds.identity_and_secrets.address_characters import HTTPS_SCHEME
from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from sds.identity_and_secrets.landlord_logs import MOST_LINES, MOST_LOG_BYTES
from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.identity_and_secrets.outbound import HOST
from sds.identity_and_secrets.secret_ages import ROTATION_AGE
from sds.landlord.approved_releases import RAW_HOST, ListAddress, list_address
from sds.landlord.backup_settings import (
    DEFAULT_DUMP_BYTES,
    DEFAULT_DUMP_SECONDS,
    DEFAULT_RETENTION_DAYS,
    MOST_DUMP_BYTES,
    MOST_DUMP_SECONDS,
    MOST_RETENTION_DAYS,
    BackupSettings,
)
from sds.landlord.docker import MIB
from sds.landlord.launch_network import NOT_PUBLIC, SUBNET_PREFIX
from sds.landlord.launches import DEFAULT_READ_CAPS, MOST_READ_CAPS, ReadCaps

DEFAULT_PROXY: Final = "coolify-proxy"
APP_ID: Final = re.compile(r"[1-9][0-9]*")
PORT: Final = re.compile(r"[1-9][0-9]{0,4}")
LARGEST_PORT: Final = 65535
DEFAULT_HEARTBEAT_FILE: Final = "/run/sds/heartbeat-address"
DEFAULT_RELEASE_HEARTBEAT_FILE: Final = "/run/sds/release-heartbeat-address"
DEFAULT_RELEASES_ADDRESS: Final = f"{HTTPS_SCHEME}{RAW_HOST}/AlobarQuest/sds/main/{RELEASE_LIST}"
HEALTH_DEFAULTS: Final = {
    "SDS_LANDLORD_CHECK_SECONDS": "60",
    "SDS_LANDLORD_STALE_SECONDS": "300",
    "SDS_LANDLORD_REAPER_SECONDS": "300",
    "SDS_LANDLORD_DISK_FREE_MIB": "5120",
    "SDS_LANDLORD_HEARTBEAT_SECONDS": "60",
}
WHOLE: Final = re.compile(r"[1-9][0-9]{0,8}")


@dataclass(frozen=True)
class LogsCaps:
    """The most lines the landlord reads from a container's logs at once, and the most bytes of
    them it sends."""

    most_lines: int
    most_bytes: int


DEFAULT_LOGS_CAPS: Final = LogsCaps(most_lines=1000, most_bytes=262_144)


@dataclass(frozen=True)
class MigrationSettings:
    """The limits on one migration's build and its run, each: CPU, memory, and seconds."""

    cpu_millicores: int
    memory_mib: int
    seconds: int


# The code's own most for each migration setting: a server's whole, and half an hour.
MOST_MIGRATION: Final = MigrationSettings(cpu_millicores=64_000, memory_mib=262_144, seconds=1800)


class SettingError(Exception):
    def __init__(self, settings: tuple[str, ...]) -> None:
        super().__init__(f"these settings are missing or of the wrong shape: {', '.join(settings)}")
        self.settings = settings


@dataclass(frozen=True)
class Settings:
    commit: str
    clients: Path
    hashes: Path
    github_app_id: str
    github_app_key: Path
    coolify_host: str
    coolify_token: Path
    docker_socket: Path
    state: Path
    launch_range: IPv4Network
    server_address: IPv4Address
    probe_port: int
    published_port: int
    private_address: IPv4Address
    private_port: int
    probe_image: str
    launch_images: tuple[str, ...]
    launch_dns: tuple[str, ...]
    served_here: tuple[str, ...]
    proxy: str
    logs_lines: int
    logs_bytes: int
    read_mib: int
    read_entries: int
    read_seconds: int
    backup_bytes: int
    backup_seconds: int
    backup_retention_days: int
    check_seconds: int
    stale_seconds: int
    reaper_seconds: int
    disk_free_mib: int
    heartbeat_seconds: int
    heartbeat_file: Path
    releases_address: ListAddress
    release_limit_seconds: int
    release_heartbeat_file: Path
    credential_age_days: int
    r2_host: str | None = None
    backup_buckets: Path | None = None
    migration_cpu_millicores: int | None = None
    migration_memory_mib: int | None = None
    migration_seconds: int | None = None

    @property
    def logs_caps(self) -> LogsCaps:
        return LogsCaps(self.logs_lines, self.logs_bytes)

    @property
    def read_caps(self) -> ReadCaps:
        return ReadCaps(self.read_mib * MIB, self.read_entries, self.read_seconds)

    @property
    def backups(self) -> BackupSettings | None:
        """The backups' settings, or none when backups aren't set."""
        if self.backup_buckets is None:
            return None
        return BackupSettings(
            self.backup_buckets,
            self.backup_bytes,
            self.backup_seconds,
            self.backup_retention_days,
        )

    @property
    def migrations(self) -> MigrationSettings | None:
        """The migrations' limits, or none when migrations aren't set."""
        cpu, memory, seconds = (
            self.migration_cpu_millicores,
            self.migration_memory_mib,
            self.migration_seconds,
        )
        if cpu is None or memory is None or seconds is None:
            return None
        return MigrationSettings(cpu, memory, seconds)


def _matching(pattern: re.Pattern[str]) -> Callable[[str], str | None]:
    return lambda given: given if pattern.fullmatch(given) else None


def _absolute(given: str) -> Path | None:
    return Path(given) if given and Path(given).is_absolute() else None


def _range(given: str) -> IPv4Network | None:
    try:
        network = ip_network(given)
    except ValueError:
        # Not swallowed: a range of another shape is a bad setting, which None says.
        return None
    if not isinstance(network, IPv4Network) or not network.is_private:
        return None
    return network if network.prefixlen <= SUBNET_PREFIX else None


def _address(given: str) -> IPv4Address | None:
    try:
        address = ip_address(given)
    except ValueError:
        # Not swallowed: an address of another shape is a bad setting, which None says.
        return None
    return address if isinstance(address, IPv4Address) else None


def _private_address(given: str) -> IPv4Address | None:
    address = _address(given)
    return address if address and any(address in each for each in NOT_PUBLIC) else None


def _public_addresses(given: str) -> tuple[str, ...] | None:
    listed = list_from(given)
    read = [_address(each) if isinstance(each, str) else None for each in listed or []]
    public = tuple(str(each) for each in read if each is not None and each.is_global)
    return public if public and len(public) == len(read) else None


def _hosts(given: str) -> tuple[str, ...] | None:
    listed = list_from(given)
    hosts = tuple(e for e in listed or [] if isinstance(e, str) and HOST.fullmatch(e))
    return hosts if listed is not None and len(hosts) == len(listed) else None


def _pinned(given: str) -> str | None:
    return given if is_a_pinned_image(given) else None


def _pinned_images(given: str) -> tuple[str, ...] | None:
    listed = list_from(given)
    images = tuple(
        each for each in listed or [] if isinstance(each, str) and is_a_pinned_image(each)
    )
    return images if images and listed is not None and len(images) == len(listed) else None


def _port(given: str) -> int | None:
    return int(given) if PORT.fullmatch(given) and int(given) <= LARGEST_PORT else None


def _between(least: int, most: int) -> Callable[[str], int | None]:
    def read(given: str) -> int | None:
        return int(given) if WHOLE.fullmatch(given) and least <= int(given) <= most else None

    return read


def _at_most(most: int) -> Callable[[str], int | None]:
    return _between(1, most)


READERS: Final[dict[str, tuple[str, Callable[[str], object]]]] = {
    "commit": ("SDS_LANDLORD_COMMIT", _matching(COMMIT)),
    "clients": ("SDS_LANDLORD_CLIENTS", _absolute),
    "hashes": ("SDS_LANDLORD_CREDENTIAL_HASHES", _absolute),
    "github_app_id": ("SDS_LANDLORD_GITHUB_APP_ID", _matching(APP_ID)),
    "github_app_key": ("SDS_LANDLORD_GITHUB_APP_KEY_FILE", _absolute),
    "coolify_host": ("SDS_LANDLORD_COOLIFY_HOST", _matching(HOST)),
    "coolify_token": ("SDS_LANDLORD_COOLIFY_TOKEN_FILE", _absolute),
    "docker_socket": ("SDS_LANDLORD_DOCKER_SOCKET", _absolute),
    "state": ("SDS_LANDLORD_STATE", _absolute),
    "launch_range": ("SDS_LANDLORD_LAUNCH_RANGE", _range),
    "server_address": ("SDS_LANDLORD_SERVER_ADDRESS", _address),
    "probe_port": ("SDS_LANDLORD_PROBE_PORT", _port),
    "published_port": ("SDS_LANDLORD_PUBLISHED_PORT", _port),
    "private_address": ("SDS_LANDLORD_PRIVATE_ADDRESS", _private_address),
    "private_port": ("SDS_LANDLORD_PRIVATE_PORT", _port),
    "launch_dns": ("SDS_LANDLORD_LAUNCH_DNS", _public_addresses),
    "served_here": ("SDS_LANDLORD_SERVED_HERE", _hosts),
    "probe_image": ("SDS_LANDLORD_PROBE_IMAGE", _pinned),
    "launch_images": ("SDS_LANDLORD_LAUNCH_IMAGES", _pinned_images),
    "proxy": ("SDS_LANDLORD_PROXY", _matching(RESOURCE_NAME)),
    "logs_lines": ("SDS_LANDLORD_LOGS_LINES", _at_most(MOST_LINES)),
    "logs_bytes": ("SDS_LANDLORD_LOGS_BYTES", _at_most(MOST_LOG_BYTES)),
    "read_mib": ("SDS_LANDLORD_READ_MIB", _at_most(MOST_READ_CAPS.most_bytes // MIB)),
    "read_entries": ("SDS_LANDLORD_READ_ENTRIES", _at_most(MOST_READ_CAPS.most_entries)),
    "read_seconds": ("SDS_LANDLORD_READ_SECONDS", _at_most(MOST_READ_CAPS.seconds)),
    "backup_bytes": ("SDS_LANDLORD_BACKUP_BYTES", _at_most(MOST_DUMP_BYTES)),
    "backup_seconds": ("SDS_LANDLORD_BACKUP_SECONDS", _at_most(MOST_DUMP_SECONDS)),
    "backup_retention_days": ("SDS_LANDLORD_BACKUP_RETENTION_DAYS", _at_most(MOST_RETENTION_DAYS)),
    "check_seconds": ("SDS_LANDLORD_CHECK_SECONDS", _between(10, 120)),
    # The least is over the longest wait between two asks and the longest an ask takes, so an
    # answer is too old only when the asks have stopped.
    "stale_seconds": ("SDS_LANDLORD_STALE_SECONDS", _between(300, 900)),
    # The least is twice the time between the reaper's passes.
    "reaper_seconds": ("SDS_LANDLORD_REAPER_SECONDS", _between(60, 900)),
    "disk_free_mib": ("SDS_LANDLORD_DISK_FREE_MIB", _between(1024, 1024 * 1024)),
    "heartbeat_seconds": ("SDS_LANDLORD_HEARTBEAT_SECONDS", _between(30, 300)),
    "heartbeat_file": ("SDS_LANDLORD_HEARTBEAT_FILE", _absolute),
}
# Each may be left out or empty, alone: it then has the default given last. The server kit gives an
# empty one, which is also what a service made before the setting has.
WITH_DEFAULTS: Final[dict[str, tuple[str, Callable[[str], object], str]]] = {
    "releases_address": ("SDS_LANDLORD_RELEASES_ADDRESS", list_address, DEFAULT_RELEASES_ADDRESS),
    # From an hour to a week.
    "release_limit_seconds": (
        "SDS_LANDLORD_RELEASE_LIMIT_SECONDS",
        _between(3600, 604_800),
        "86400",
    ),
    "release_heartbeat_file": (
        "SDS_LANDLORD_RELEASE_HEARTBEAT_FILE",
        _absolute,
        DEFAULT_RELEASE_HEARTBEAT_FILE,
    ),
    "credential_age_days": (
        "SDS_LANDLORD_CREDENTIAL_AGE_DAYS",
        _at_most(ROTATION_AGE.days),
        str(ROTATION_AGE.days),
    ),
}
# Each group is set together or not at all: unset, no database is backed up, and no migration is
# run.
OPTIONAL: Final[tuple[dict[str, tuple[str, Callable[[str], object]]], ...]] = (
    {
        "r2_host": ("SDS_LANDLORD_R2_HOST", _matching(HOST)),
        "backup_buckets": ("SDS_LANDLORD_BACKUP_BUCKETS", _absolute),
    },
    {
        "migration_cpu_millicores": (
            "SDS_LANDLORD_MIGRATION_CPU_MILLICORES",
            _at_most(MOST_MIGRATION.cpu_millicores),
        ),
        "migration_memory_mib": (
            "SDS_LANDLORD_MIGRATION_MEMORY_MIB",
            _at_most(MOST_MIGRATION.memory_mib),
        ),
        "migration_seconds": ("SDS_LANDLORD_MIGRATION_SECONDS", _at_most(MOST_MIGRATION.seconds)),
    },
)
DEFAULTS: Final = {
    "SDS_LANDLORD_PROXY": DEFAULT_PROXY,
    "SDS_LANDLORD_LOGS_LINES": str(DEFAULT_LOGS_CAPS.most_lines),
    "SDS_LANDLORD_LOGS_BYTES": str(DEFAULT_LOGS_CAPS.most_bytes),
    "SDS_LANDLORD_READ_MIB": str(DEFAULT_READ_CAPS.most_bytes // MIB),
    "SDS_LANDLORD_READ_ENTRIES": str(DEFAULT_READ_CAPS.most_entries),
    "SDS_LANDLORD_READ_SECONDS": str(DEFAULT_READ_CAPS.seconds),
    "SDS_LANDLORD_BACKUP_BYTES": str(DEFAULT_DUMP_BYTES),
    "SDS_LANDLORD_BACKUP_SECONDS": str(DEFAULT_DUMP_SECONDS),
    "SDS_LANDLORD_BACKUP_RETENTION_DAYS": str(DEFAULT_RETENTION_DAYS),
    **HEALTH_DEFAULTS,
    "SDS_LANDLORD_HEARTBEAT_FILE": DEFAULT_HEARTBEAT_FILE,
}


def settings_from(environment: Mapping[str, str]) -> Settings:
    read, bad = {}, []
    given = [
        (field, name, reader(environment.get(name, DEFAULTS.get(name, ""))))
        for field, (name, reader) in READERS.items()
    ] + [
        (field, name, reader(environment.get(name) or default))
        for field, (name, reader, default) in WITH_DEFAULTS.items()
    ]
    for field, name, value in given:
        if value is None:
            bad.append(name)
        read[field] = value
    for group in OPTIONAL:
        bad.extend(_read_group(group, environment, read))
    if bad:
        raise SettingError(tuple(bad))
    return Settings(**read)


def _read_group(
    group: dict[str, tuple[str, Callable[[str], object]]],
    environment: Mapping[str, str],
    read: dict[str, object],
) -> list[str]:
    """Reads a group set together into `read`; the names of its bad settings, each of them when
    some are set and some aren't."""
    given = [field for field, (name, _) in group.items() if environment.get(name)]
    bad = []
    for field in given:
        name, reader = group[field]
        read[field] = reader(environment[name])
        if read[field] is None:
            bad.append(name)
    if given and len(given) != len(group):
        bad.extend(name for name, _ in group.values() if name not in bad)
    return bad
