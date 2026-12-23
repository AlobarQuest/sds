"""The landlord's list of each client's resources (D-126), its own TOML file, read whole at each
ask so a change to it needs no restart. The landlord refuses a name not on the asking client's list
on this list alone, never on anything an ask claims (rule 18).

The shape, under `[clients.<client>]`, where every name is a lowercase DNS label:

- `[clients.<client>.repositories.<name>]`: the repository the name stands for, `repository`, as
  `owner/name`, and the GitHub App's `installation` id that reaches it.
- `[clients.<client>.apps]`: each name as a key, and the Coolify application's uuid it stands for.
- `[clients.<client>.share]`: the client's share of the server (D-155), `cpu_millicores` and
  `memory_mib`, each a positive whole number. A client with no share listed starts no launch and
  creates nothing.
- `[clients.<client>.standing.<name>]`: the `cpu_millicores` and `memory_mib` of one of SDS's own
  containers that stand for the client and that the landlord didn't create, such as its instance,
  its record's database, and the landlord itself. Each counts toward the client's share.
- `[clients.<client>.hosting]`: where the onboarding asks create the client's resources in Coolify
  (`HOSTING_KEYS`): the uuids of its `project`, `server`, and the GitHub App Coolify reaches its
  repositories through (`github_app`), its `environment`'s name, its two networks (D-155) by name,
  `apps_network` and `instance_network`, each with its Coolify destination's uuid
  (`apps_destination`, `instance_destination`), and the Change Manager and Postgres images to create
  for it, each pinned by its digest (`change_manager_image`, `database_image`, rule 33). A client
  with no hosting listed creates nothing.

The resources the landlord created for a client are in its journal, not here (`created`). A name
stands for one resource: a name listed twice, for one client or two, a network's among them, makes
the list unreadable. A list it can't read whole raises `ListError`, naming what's wrong.
"""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME

REPOSITORY_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
# A Coolify application's uuid, which Coolify makes of lowercase letters and digits.
APP_ID: Final = RESOURCE_NAME
CLIENT_KEYS: Final = frozenset({"repositories", "apps", "share", "standing", "hosting"})
REPOSITORY_KEYS: Final = frozenset({"repository", "installation"})
SHARE_KEYS: Final = frozenset({"cpu_millicores", "memory_mib"})
IMAGE_KEYS: Final = frozenset({"change_manager_image", "database_image"})
HOSTING_KEYS: Final = frozenset(
    {
        "project",
        "environment",
        "server",
        "github_app",
        "apps_network",
        "apps_destination",
        "instance_network",
        "instance_destination",
        *IMAGE_KEYS,
    }
)


class ListError(Exception):
    """The list can't be read whole. The message says what's wrong."""


@dataclass(frozen=True)
class Repository:
    full_name: str
    installation: int

    @property
    def name(self) -> str:
        return self.full_name.split("/")[1]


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
class Client:
    """The client's resources by name: its repositories, its apps (each a Coolify application's
    uuid), its databases (each a Coolify database's uuid), its share, its hosting, and the limits of
    SDS's own containers that stand for it, by their names."""

    repositories: Mapping[str, Repository]
    apps: Mapping[str, str]
    share: Share | None = None
    hosting: Hosting | None = None
    databases: Mapping[str, str] = field(default_factory=dict)
    standing: Mapping[str, Share] = field(default_factory=dict)

    def names(self) -> tuple[str, ...]:
        """Every name the client holds, its resources' and its networks', each as often as it's
        given."""
        networks = () if self.hosting is None else self.hosting.networks()
        return (*self.repositories, *self.apps, *self.databases, *networks)

    def repository_named(self, full_name: str) -> Repository | None:
        """The client's repository whose full name is `full_name`, or None when it has none."""
        return next(
            (each for each in self.repositories.values() if each.full_name == full_name), None
        )


# A client with nothing on the list: every name it asks for is refused.
NOBODYS: Final = Client(repositories={}, apps={})


def read_clients(path: Path) -> dict[str, Client]:
    """Each client's resources, by the client's name."""
    try:
        listed = tomllib.loads(path.read_text())
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ListError(f"the list can't be read: {type(error).__name__}") from None
    if set(listed) != {"clients"} or not isinstance(listed["clients"], dict):
        raise ListError("the list holds one table, clients, and nothing else")
    clients = {
        _name(client, "a client"): _client(each) for client, each in listed["clients"].items()
    }
    names = [name for client in clients.values() for name in client.names()]
    if len(names) != len(set(names)):
        raise ListError("the list names one resource twice")
    return clients


def _name(name: object, what: str) -> str:
    if not isinstance(name, str) or RESOURCE_NAME.fullmatch(name) is None:
        raise ListError(f"the list names {what} with what isn't a lowercase DNS label")
    return name


def _client(listed: object) -> Client:
    if not isinstance(listed, dict) or not set(listed) <= CLIENT_KEYS:
        raise ListError(f"a client lists {', '.join(sorted(CLIENT_KEYS))}, and nothing else")
    repositories = listed.get("repositories", {})
    apps = listed.get("apps", {})
    standing = listed.get("standing", {})
    if not all(isinstance(each, dict) for each in (repositories, apps, standing)):
        raise ListError("a client's repositories, apps, and standing are each a table")
    return Client(
        repositories={_name(n, "a repository"): _repository(r) for n, r in repositories.items()},
        apps={_name(n, "an app"): _app(app) for n, app in apps.items()},
        share=_share(listed["share"]) if "share" in listed else None,
        hosting=_hosting(listed["hosting"]) if "hosting" in listed else None,
        standing={_name(n, "a container"): _share(limits) for n, limits in standing.items()},
    )


def _hosting(listed: object) -> Hosting:
    if not isinstance(listed, dict) or set(listed) != HOSTING_KEYS:
        raise ListError("a hosting gives each of its keys, and nothing else")
    images = {key: listed[key] for key in IMAGE_KEYS}
    if not all(is_a_pinned_image(image) for image in images.values()):
        raise ListError("a hosting's images are each pinned by its digest")
    named = {
        key: _name(value, "a hosting's uuid or network")
        for key, value in listed.items()
        if key not in IMAGE_KEYS
    }
    if named["apps_network"] == named["instance_network"]:
        raise ListError("a client's apps network and instance network are two networks")
    return Hosting(**named, **images)


def _share(listed: object) -> Share:
    if not isinstance(listed, dict) or set(listed) != SHARE_KEYS:
        raise ListError(
            "a share, or a container's limits, gives cpu_millicores and memory_mib, nothing else"
        )
    if any(type(value) is not int or value < 1 for value in listed.values()):
        raise ListError("a share, or a container's limits, are positive whole numbers")
    return Share(listed["cpu_millicores"], listed["memory_mib"])


def _repository(listed: object) -> Repository:
    if not isinstance(listed, dict) or set(listed) != REPOSITORY_KEYS:
        raise ListError("a repository gives its repository and its installation, and nothing else")
    full_name, installation = listed["repository"], listed["installation"]
    if not isinstance(full_name, str) or REPOSITORY_NAME.fullmatch(full_name) is None:
        raise ListError("a repository is owner/name")
    if type(installation) is not int or installation < 1:
        raise ListError("an installation is a positive whole number")
    return Repository(full_name, installation)


def _app(app: object) -> str:
    if not isinstance(app, str) or APP_ID.fullmatch(app) is None:
        raise ListError("an app stands for a Coolify application's uuid")
    return app
