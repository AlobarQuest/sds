"""The landlord's list of each client's resources (D-126), its own TOML file, and what it has to
look like. The landlord refuses a name not on the asking client's list on this list alone, never on
anything an ask claims (rule 18). `client_list` reads it at each ask and says which list is used.

The shape, under `[clients.<client>]`, where every name is a lowercase DNS label:

- `[clients.<client>.repositories.<name>]`: the repository the name stands for, `repository`, as
  `owner/name`, and the GitHub App's `installation` id that reaches it.
- `[clients.<client>.apps]`: each name as a key, and the Coolify application's uuid it stands for.
- `[clients.<client>.record]`: the client's own record, which its instance may ask to have backed up
  and nothing else: the landlord's `name` for it, its Coolify database's `uuid`, and its
  `database`'s name inside PostgreSQL. It's apart from the client's databases, so nothing that takes
  one of those reaches it, and its name and uuid are no other resource's on the list; `standing`
  may give its container's limits under the same name. A client with none listed has no record to
  back up.
- `[clients.<client>.share]`: the client's share of the server (D-155), `cpu_millicores` and
  `memory_mib`, each a positive whole number. A client with no share listed starts no launch and
  creates nothing.
- `[clients.<client>.standing.<name>]`: the `cpu_millicores` and `memory_mib` of one of SDS's own
  containers that stand for the client and that the landlord didn't create, such as its instance,
  its record's database, and the landlord itself. Each counts toward the client's share.
- `[clients.<client>.hosting]`: where the onboarding asks create the client's resources in Coolify
  (`Hosting`): the uuids of its `project`, `server`, and the GitHub App Coolify reaches its
  repositories through (`github_app`), its `environment`'s name, its two networks (D-155) by name,
  `apps_network` and `instance_network`, each with its Coolify destination's uuid
  (`apps_destination`, `instance_destination`), and the Change Manager and Postgres images to create
  for it, each pinned by its digest (`change_manager_image`, `database_image`, rule 33). A client
  with no hosting listed creates nothing.
- `[clients.<client>.public_names]`: the public names the proxy serves for the client, two lists of
  hosts, `change_manager`, its Change Manager's, and `apps`, its members' apps' (`client_names`). A
  client with none listed has none. There's no place here for an instance or the landlord, since
  neither has a public name.

The resources the landlord created for a client are in its journal, not here (`created`), and what
no two clients may both hold is in `held_twice`, but for a record's, which is here
(`shared_with_a_record`). A list not of this shape raises `ListError`, which
names every problem by its key and gives no value.
"""

import re
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Final

from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME
from sds.identity_and_secrets.outbound import HOST
from sds.landlord.postgres_commands import DATABASE_NAME

REPOSITORY_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
# A Coolify application's uuid, which Coolify makes of lowercase letters and digits.
APP_ID: Final = RESOURCE_NAME
CLIENT_KEYS: Final = frozenset(
    {"repositories", "apps", "record", "share", "standing", "hosting", "public_names"}
)
SHARE_KEYS: Final = frozenset({"cpu_millicores", "memory_mib"})
IMAGE_KEYS: Final = frozenset({"change_manager_image", "database_image"})


class ListError(Exception):
    """A file of the landlord's, its list or its buckets, can't be used. `problems` says each thing
    wrong with it, by key, and never a value."""

    def __init__(self, *problems: str) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Repository:
    full_name: str
    installation: int

    @property
    def name(self) -> str:
        return self.full_name.split("/")[1]


@dataclass(frozen=True)
class Record:
    """A client's record: the landlord's name for it, its Coolify database's uuid, and its
    database's name there."""

    name: str
    uuid: str
    database: str


@dataclass(frozen=True)
class Share:
    cpu_millicores: int
    memory_mib: int


@dataclass(frozen=True)
class Hosting:
    """Where the client's new resources go in Coolify, as its list gives it."""

    project: str
    environment: str
    server: str
    github_app: str
    apps_network: str
    apps_destination: str
    instance_network: str
    instance_destination: str
    change_manager_image: str
    database_image: str

    def networks(self) -> tuple[str, str]:
        return (self.apps_network, self.instance_network)


@dataclass(frozen=True)
class PublicNames:
    """The public names of one client's Change Manager and of its members' apps."""

    change_manager: tuple[str, ...] = ()
    apps: tuple[str, ...] = ()


@dataclass(frozen=True)
class Client:
    """The client's resources by name: its repositories, its apps (each a Coolify application's
    uuid), its databases (each a Coolify database's uuid), its share, its hosting, its public names,
    the limits of SDS's own containers that stand for it, by their names, and its record."""

    repositories: Mapping[str, Repository]
    apps: Mapping[str, str]
    share: Share | None = None
    hosting: Hosting | None = None
    databases: Mapping[str, str] = field(default_factory=dict)
    standing: Mapping[str, Share] = field(default_factory=dict)
    public_names: PublicNames = field(default_factory=PublicNames)
    record: Record | None = None

    def names(self) -> tuple[str, ...]:
        """Every name the client holds, its resources', its record's, and its networks', each as
        often as it's given."""
        networks = () if self.hosting is None else self.hosting.networks()
        record = () if self.record is None else (self.record.name,)
        return (*self.repositories, *self.apps, *self.databases, *record, *networks)

    def repository_named(self, full_name: str) -> Repository | None:
        """The client's repository whose full name is `full_name`, or None when it has none."""
        return next(
            (each for each in self.repositories.values() if each.full_name == full_name), None
        )


# A client with nothing on the list: every name it asks for is refused.
NOBODYS: Final = Client(repositories={}, apps={})


@dataclass(frozen=True)
class _Shape:
    """What a value has to be, and how a problem says so."""

    fits: Callable[[Any], bool]
    said: str


def _matching(pattern: re.Pattern[str], said: str) -> _Shape:
    return _Shape(lambda v: isinstance(v, str) and pattern.fullmatch(v) is not None, said)


_LABEL: Final = _matching(RESOURCE_NAME, "a lowercase DNS label")
_APP: Final = _matching(APP_ID, "a Coolify application's uuid")
_RECORD: Final = {
    "name": _LABEL,
    "uuid": _matching(RESOURCE_NAME, "a Coolify database's uuid"),
    "database": _matching(DATABASE_NAME, "a database's name"),
}
_WHOLE: Final = _Shape(lambda v: type(v) is int and v >= 1, "a positive whole number")
_IMAGE: Final = _Shape(is_a_pinned_image, "an image pinned by its digest")
_HOSTS: Final = _Shape(
    lambda v: isinstance(v, list) and all(isinstance(e, str) and HOST.fullmatch(e) for e in v),
    "a list of public hosts",
)
_REPOSITORY: Final = {
    "repository": _matching(REPOSITORY_NAME, "owner/name"),
    "installation": _WHOLE,
}
_SHARE: Final = dict.fromkeys(sorted(SHARE_KEYS), _WHOLE)
_HOSTING: Final = {
    each.name: _IMAGE if each.name in IMAGE_KEYS else _LABEL for each in fields(Hosting)
}
_PUBLIC_NAMES: Final = {each.name: _HOSTS for each in fields(PublicNames)}


def read_list(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        raise ListError(f"the list can't be read: {type(error).__name__}") from None


def clients_from(given: bytes) -> dict[str, Client]:
    """Each client's resources, by the client's name, from the list's content, or `ListError`
    naming everything in it that isn't of its shape."""
    try:
        listed = tomllib.loads(given.decode())
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        # The error's text can quote the list, so only its type is said.
        raise ListError(f"the list isn't TOML: {type(error).__name__}") from None
    problems = [f"{key}: nothing declares it" for key in listed if key != "clients"]
    if "clients" not in listed:
        problems.append("clients: it's missing")
    named = _named(listed.get("clients", {}), "clients", problems)
    clients = {name: _client(each, f"clients.{name}", problems) for name, each in named.items()}
    # Only once all of it is of its shape, so that each value compared is one.
    problems = problems or shared_with_a_record(clients, {}, {})
    if problems:
        raise ListError(*problems)
    return clients


def shared_with_a_record(
    clients: Mapping[str, Client], names: Mapping[str, str], uuids: Mapping[str, str]
) -> list[str]:
    """Each name or uuid of a client's record that's anything else's too, by the two keys that give
    it and never by its value. `names` and `uuids` are what's held outside the list, each with what
    a problem calls it. What a client's `databases` holds comes from there, so it isn't read."""
    held_names, held_uuids = dict(names), dict(uuids)
    for client, each in clients.items():
        at = f"clients.{client}"
        held_names |= {name: f"{at}.repositories.{name}" for name in each.repositories}
        held_names |= {name: f"{at}.apps.{name}" for name in each.apps}
        held_uuids |= {uuid: f"{at}.apps.{name}" for name, uuid in each.apps.items()}
        if each.hosting is not None:
            held_names[each.hosting.apps_network] = f"{at}.hosting.apps_network"
            held_names[each.hosting.instance_network] = f"{at}.hosting.instance_network"
    problems = []
    for client, each in clients.items():
        if (record := each.record) is None:
            continue
        given = (("name", record.name, held_names), ("uuid", record.uuid, held_uuids))
        for key, value, held in given:
            at = f"clients.{client}.record.{key}"
            if (before := held.setdefault(value, at)) != at:
                problems.append(f"{at}: it's the same {key} as {before}")
    return problems


def _table(given: object, at: str, problems: list[str]) -> dict[str, Any]:
    if isinstance(given, dict):
        return given
    problems.append(f"{at}: it isn't a table")
    return {}


def _named(given: object, at: str, problems: list[str]) -> dict[str, Any]:
    """A table whose keys are names."""
    table = _table(given, at, problems)
    problems += [
        f"{at}.{name}: its name isn't {_LABEL.said}" for name in table if not _LABEL.fits(name)
    ]
    return table


def _fields(
    given: object, at: str, shapes: Mapping[str, _Shape], problems: list[str]
) -> dict[str, Any] | None:
    """The table's values, one for each of `shapes` and nothing else; None, each problem said,
    when it isn't so."""
    table = _table(given, at, problems)
    if not isinstance(given, dict):
        return None
    found = [f"{at}.{key}: nothing declares it" for key in table if key not in shapes]
    found += [f"{at}.{key}: it's missing" for key in shapes if key not in table]
    found += [
        f"{at}.{key}: it isn't {shape.said}"
        for key, shape in shapes.items()
        if key in table and not shape.fits(table[key])
    ]
    problems += found
    return None if found else table


def _client(given: object, at: str, problems: list[str]) -> Client:
    table = _table(given, at, problems)
    problems += [f"{at}.{key}: nothing declares it" for key in table if key not in CLIENT_KEYS]

    def each_named(key: str) -> dict[str, Any]:
        return _named(table.get(key, {}), f"{at}.{key}", problems)

    def one(key: str, shapes: Mapping[str, _Shape]) -> dict[str, Any] | None:
        return _fields(table[key], f"{at}.{key}", shapes, problems) if key in table else None

    repositories = {
        name: _fields(each, f"{at}.repositories.{name}", _REPOSITORY, problems)
        for name, each in each_named("repositories").items()
    }
    standing = {
        name: _fields(each, f"{at}.standing.{name}", _SHARE, problems)
        for name, each in each_named("standing").items()
    }
    apps = each_named("apps")
    problems += [
        f"{at}.apps.{name}: it isn't {_APP.said}"
        for name, app in apps.items()
        if not _APP.fits(app)
    ]
    record = one("record", _RECORD)
    share, hosting = one("share", _SHARE), one("hosting", _HOSTING)
    if hosting is not None and hosting["apps_network"] == hosting["instance_network"]:
        problems.append(f"{at}.hosting.instance_network: it's {at}.hosting.apps_network too")
    names = one("public_names", _PUBLIC_NAMES) or {}
    return Client(
        repositories={
            name: Repository(each["repository"], each["installation"])
            for name, each in repositories.items()
            if each is not None
        },
        apps=apps,
        share=None if share is None else Share(**share),
        hosting=None if hosting is None else Hosting(**hosting),
        standing={name: Share(**each) for name, each in standing.items() if each is not None},
        public_names=PublicNames(**{kind: tuple(hosts) for kind, hosts in names.items()}),
        record=None if record is None else Record(**record),
    )
