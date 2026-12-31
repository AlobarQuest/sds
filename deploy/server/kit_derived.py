"""What the kit works out from the settings file, so nobody types it: each resource's name, and the
settings each part of SDS starts on. `read_settings` reads the whole file, each part's own settings
with that part's own reader (rule 20).

A client has three networks (D-155): its apps', its instance's, and the one its instance shares with
the landlord. The instance's container has a fixed name; the landlord's and the record's are the
ones Coolify gives, known once each is made.
"""

import json
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlsplit

from kit_settings import (
    CHANGE_MANAGER,
    INSTANCE,
    LANDLORD,
    PROBE,
    RECORD,
    KitSettings,
    read_file,
)

from sds.change_manager.settings import read_change_managers_settings
from sds.identity_and_secrets.login_settings import EVERY_LOGIN_SETTING
from sds.instance.settings import SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.landlord.client_list import good_clients
from sds.landlord.clients import ListError, instances_container, read_list
from sds.landlord.settings import (
    DEFAULT_HEARTBEAT_FILE,
    OPTIONAL,
    WITH_DEFAULTS,
    SettingError,
    settings_from,
)
from sds.landlord.settings import READERS as LANDLORDS
from sds.modules.toolchain.launch_image import NPM_LAUNCH_IMAGE

ENVIRONMENT: Final = "production"
LANDLORD_NAME: Final = "sds-landlord"
RECORD_PORT: Final = 5432
# A host Coolify names when it makes it, before it has.
NOT_YET: Final = "not-yet-made"
# Where the landlord's image keeps its state and reads its placed files.
STATE: Final = "/var/lib/sds-landlord"
CLIENTS_FILE: Final = f"{STATE}/clients.toml"
HASHES_FILE: Final = f"{STATE}/hashes.json"
LAUNCHES_FOLDER: Final = f"{STATE}/launches"
GITHUB_APP_KEY: Final = "github-app-key"
COOLIFY_TOKEN: Final = "coolify-token"
DOCKER_SOCKET: Final = "/var/run/docker.sock"
# What the kit keeps on the server itself, for root alone.
SETTINGS_FOLDER: Final = "opt/sds"
# The image gives this one itself, so the kit never does.
IMAGES_OWN: Final = "SDS_LANDLORD_COMMIT"
# The landlord's setting that names its buckets file.
[BUCKETS_SETTING] = [each["backup_buckets"][0] for each in OPTIONAL if "backup_buckets" in each]
# Change Manager's settings that are the instance's too, with the same value.
SHARED: Final = ("login_service", "login_service_published_keys", "change_manager", "wardens_view")


@dataclass(frozen=True)
class Names:
    """A client's names on the server and in Coolify."""

    client: str

    @property
    def project(self) -> str:
        return f"sds-{self.client}"

    @property
    def apps_network(self) -> str:
        return f"sds-{self.client}-apps"

    @property
    def instance_network(self) -> str:
        return f"sds-{self.client}-instance"

    @property
    def landlord_network(self) -> str:
        return f"sds-{self.client}-landlord"

    @property
    def instance(self) -> str:
        return instances_container(self.client)

    @property
    def record(self) -> str:
        return f"{self.client}-record"

    @property
    def change_manager(self) -> str:
        return f"{self.client}-change-manager"

    @property
    def first_copy(self) -> str:
        """Where the kit and the put-back pass have the landlord make the instance's credential, in
        its own container. No client's name holds a dot, so it's no other client's file."""
        return f"{STATE}/{self.client}.first-credential"

    @property
    def persons_credential(self) -> str:
        """Where a person has the landlord make one, as `docs/operations/exposed-secret.md` says.
        The kit removes it, and the pass never touches it."""
        return f"{STATE}/{self.client}-credential"


def read_settings(path: Path) -> KitSettings:
    """The settings file at `path`, or `SettingsRefusedError` naming every setting that's bad."""
    settings = read_file(path)
    if problems := _of_no_part(settings):
        raise SettingsRefusedError(tuple(problems))
    problems = _given_twice(settings)
    for table, check in (
        (LANDLORD, _landlords_problems),
        (INSTANCE, _instances_problems),
        (CHANGE_MANAGER, _change_managers_problems),
        ("client", _lists_problems),
        ("backups", _backups_problems),
    ):
        problems += [f"{table}: {problem}" for problem in check(settings)]
    if problems:
        raise SettingsRefusedError(tuple(problems))
    return settings


def _of_no_part(settings: KitSettings) -> list[str]:
    """Each value that no part's settings can hold, such as a date."""
    problems = []
    tables = {INSTANCE: settings.instance, CHANGE_MANAGER: settings.change_manager}
    for table, given in (tables | {"client": settings.client}).items():
        for name, value in given.items():
            try:
                json.dumps(value)
            except TypeError:
                # Not swallowed: named, and the file is refused for it.
                problems.append(f"{table}.{name}: it's of the wrong shape")
    return problems


def _derived_for_the_landlord(settings: KitSettings) -> dict[str, str]:
    server, coolify = settings.server, settings.coolify
    return {
        "SDS_LANDLORD_CLIENTS": CLIENTS_FILE,
        "SDS_LANDLORD_CREDENTIAL_HASHES": HASHES_FILE,
        "SDS_LANDLORD_GITHUB_APP_KEY_FILE": f"/run/sds/{GITHUB_APP_KEY}",
        "SDS_LANDLORD_COOLIFY_HOST": coolify["host"],
        "SDS_LANDLORD_COOLIFY_TOKEN_FILE": f"/run/sds/{COOLIFY_TOKEN}",
        "SDS_LANDLORD_DOCKER_SOCKET": DOCKER_SOCKET,
        "SDS_LANDLORD_STATE": LAUNCHES_FOLDER,
        "SDS_LANDLORD_LAUNCH_RANGE": str(server["launch_subnet"]),
        "SDS_LANDLORD_SERVER_ADDRESS": str(server["address"]),
        "SDS_LANDLORD_PROBE_PORT": str(server["probe_port"]),
        "SDS_LANDLORD_PUBLISHED_PORT": str(server["published_port"]),
        "SDS_LANDLORD_PRIVATE_ADDRESS": str(server["private_address"]),
        "SDS_LANDLORD_PRIVATE_PORT": str(server["private_port"]),
        "SDS_LANDLORD_LAUNCH_DNS": json.dumps(server["launch_dns"]),
        "SDS_LANDLORD_SERVED_HERE": json.dumps(server["served_here"]),
        "SDS_LANDLORD_PROBE_IMAGE": settings.images[PROBE],
        "SDS_LANDLORD_LAUNCH_IMAGES": json.dumps([NPM_LAUNCH_IMAGE]),
        "SDS_LANDLORD_PROXY": server["proxy"],
        "SDS_LANDLORD_HEARTBEAT_FILE": DEFAULT_HEARTBEAT_FILE,
        # The landlord's own default, where `kit_secrets` places it. A service made before this
        # setting never shows a value, so one here would stop the kit there.
        "SDS_LANDLORD_RELEASE_HEARTBEAT_FILE": "",
    }


def _derived_for_the_instance(settings: KitSettings, landlord: str, record: str) -> dict[str, Any]:
    names = Names(settings.name)
    return {
        "client_name": settings.name,
        "instance_name": names.instance,
        "record_host": record,
        "record_port": RECORD_PORT,
        "landlord_host": landlord,
        "change_manager_container": names.change_manager,
        "change_manager_host": change_managers_host(settings),
    }


def landlords_own(settings: KitSettings) -> dict[str, str]:
    """The settings the file's `[landlord]` gives, by their environment variables' names. An
    optional one left out is empty, which the landlord reads as unset."""
    optional = {name: "" for group in OPTIONAL for name, _ in group.values()}
    optional |= {name: "" for name, _, _ in WITH_DEFAULTS.values()}
    return optional | dict(settings.landlord)


def landlords_environment(settings: KitSettings) -> dict[str, str]:
    """All of the landlord's settings, by their environment variables' names."""
    return landlords_own(settings) | _derived_for_the_landlord(settings)


def instances_settings(settings: KitSettings, landlord: str, record: str) -> str:
    """The instance's settings file, with the landlord's and the record's containers' names."""
    return _toml(dict(settings.instance) | _derived_for_the_instance(settings, landlord, record))


def change_managers_settings(settings: KitSettings) -> str:
    """Change Manager's settings file."""
    shared = {name: settings.instance[name] for name in SHARED if name in settings.instance}
    address = {"instance_address": Names(settings.name).instance}
    return _toml(shared | dict(settings.change_manager) | address)


def records_entry(settings: KitSettings, uuid: str) -> dict[str, str]:
    """The client's record as the landlord's list names it, `uuid` its database's in Coolify."""
    # One that's missing is refused as the instance's setting, and as this list's.
    given = settings.instance
    return {
        "name": Names(settings.name).record,
        "uuid": uuid,
        "database": given.get("record_database", ""),
        "role": given.get("record_role", ""),
    }


def landlords_part(
    settings: KitSettings, project: str, destinations: Mapping[str, str], record: str
) -> dict[str, Any]:
    """The client's part of the landlord's list: its resources, its record, by its database's uuid
    in Coolify, `record`, its share, SDS's containers that stand for it (Change Manager is the
    landlord's to create, so it's counted there), where its new resources go, by Coolify's uuids of
    its `project` and of each network's destination, and its public names."""
    names, images = Names(settings.name), settings.images
    standing = {
        LANDLORD_NAME: settings.limits[LANDLORD],
        names.record: settings.limits[RECORD],
        names.instance: settings.limits[INSTANCE],
    }
    hosting = {
        "project": project,
        "environment": ENVIRONMENT,
        "server": settings.coolify["server"],
        "github_app": settings.coolify["github_app"],
        "apps_network": names.apps_network,
        "apps_destination": destinations[names.apps_network],
        "instance_network": names.instance_network,
        "instance_destination": destinations[names.instance_network],
        "change_manager_image": images[CHANGE_MANAGER],
        "database_image": images[RECORD],
    }
    return {
        "repositories": settings.client["repositories"],
        "apps": settings.client["apps"],
        "record": records_entry(settings, record),
        "share": asdict(settings.share),
        "standing": {name: asdict(limits) for name, limits in standing.items()},
        "hosting": hosting,
        "public_names": {
            "change_manager": [change_managers_host(settings)],
            "apps": list(settings.client["app_hosts"]),
        },
    }


def planned_part(settings: KitSettings) -> dict[str, Any]:
    """The client's part of the list before Coolify has given a uuid of it. What stands in for each
    is the client's own, so two clients' parts can be checked together."""
    names, not_yet = Names(settings.name), f"{NOT_YET}-{settings.name}"
    destinations = {names.apps_network: not_yet, names.instance_network: not_yet}
    return landlords_part(settings, not_yet, destinations, not_yet)


def whole_list(parts: Mapping[str, Any]) -> str:
    """The landlord's list, of each client's part by the client's name."""
    return _toml({"clients": dict(parts)})


def change_managers_host(settings: KitSettings) -> str:
    """The host of Change Manager's own address, or `` when the setting isn't an address."""
    given = settings.change_manager.get("change_manager_address")
    return (urlsplit(given).hostname or "") if isinstance(given, str) else ""


def _given_twice(settings: KitSettings) -> list[str]:
    ours = {
        LANDLORD: (settings.landlord, {*_derived_for_the_landlord(settings), IMAGES_OWN}),
        INSTANCE: (settings.instance, set(_derived_for_the_instance(settings, "", ""))),
        CHANGE_MANAGER: (settings.change_manager, {*SHARED, "instance_address"}),
    }
    return [
        f"{table}.{name}: the kit gives it"
        for table, (given, derived) in ours.items()
        for name in given
        if name in derived
    ]


def _landlords_problems(settings: KitSettings) -> list[str]:
    declared = {name for group in (LANDLORDS, *OPTIONAL) for name, _ in group.values()}
    declared |= {name for name, _, _ in WITH_DEFAULTS.values()}
    problems = [
        f"{name}: nothing declares it" for name in settings.landlord if name not in declared
    ]
    texts = {name: each for name, each in settings.landlord.items() if isinstance(each, str)}
    problems += [f"{name}: it isn't text" for name in settings.landlord if name not in texts]
    given = landlords_environment(settings)
    # Every one is given, though the landlord has a default for some: the file says what it runs on.
    missing = [name for name, _ in LANDLORDS.values() if name not in given and name != IMAGES_OWN]
    problems += [f"{name}: it's missing" for name in missing]
    if not problems:
        try:
            settings_from(given | {IMAGES_OWN: "0" * 40})
        except SettingError as error:
            problems += [f"{name}: it's of the wrong shape" for name in error.settings]
    return problems


def _backups_problems(settings: KitSettings) -> list[str]:
    """The kit writes the buckets file beside the landlord's list, where the copy of the landlord's
    state looks for it, and never over a file of the landlord's own."""
    given = settings.landlord.get(BUCKETS_SETTING)
    path = Path(given if isinstance(given, str) else "/")
    names = Names(settings.name)
    copies = (names.first_copy, names.persons_credential)
    kept = (CLIENTS_FILE, HASHES_FILE, LAUNCHES_FOLDER, *copies)
    theirs = {Path(each) for each in kept}
    if not settings.backups or (path.parent == Path(STATE) and path not in theirs):
        return []
    return [f"it needs landlord.{BUCKETS_SETTING}, a file of its own directly in {STATE}"]


def _instances_problems(settings: KitSettings) -> tuple[str, ...]:
    text = instances_settings(settings, NOT_YET, NOT_YET)
    return _problems_in(text, read_the_instances_settings)


def _change_managers_problems(settings: KitSettings) -> tuple[str, ...]:
    # A shared setting that's missing or bad is the instance's to name.
    ours = tuple(setting.name for setting in EVERY_LOGIN_SETTING)
    problems = _problems_in(change_managers_settings(settings), read_change_managers_settings)
    return tuple(each for each in problems if each.partition(":")[0] not in ours)


def _lists_problems(settings: KitSettings) -> tuple[str, ...]:
    listed = whole_list({settings.name: planned_part(settings)})
    served_here = settings.server["served_here"]
    return _problems_in(listed, lambda path: good_clients(read_list(path), {}, served_here))


def _problems_in(text: str, reads: Callable[[Path], object]) -> tuple[str, ...]:
    """What `reads`, a part's own reader, refuses in `text`, its file."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "settings.toml"
        path.write_text(text)
        try:
            reads(path)
        except SettingsRefusedError as refusal:
            return refusal.problems
        except ListError as error:
            return error.problems
    return ()


def _toml(values: Mapping[str, Any]) -> str:
    return "".join(f"{name} = {_value(value)}\n" for name, value in values.items())


def _value(value: Any) -> str:
    """One TOML value. JSON's text, numbers, and true and false are TOML's too, and a table inside
    is written inline."""
    if isinstance(value, dict):
        inside = ", ".join(f"{json.dumps(name)} = {_value(each)}" for name, each in value.items())
        return f"{{{inside}}}"
    if isinstance(value, list):
        return f"[{', '.join(_value(each) for each in value)}]"
    return json.dumps(value, ensure_ascii=False)
