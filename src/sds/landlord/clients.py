"""The landlord's list of each client's resources (D-126), its own TOML file, read whole at each
ask so a change to it needs no restart. The landlord refuses a name not on the asking client's list
on this list alone, never on anything an ask claims (rule 18).

The shape, under `[clients.<client>]`, where every name is a lowercase DNS label:

- `[clients.<client>.repositories.<name>]`: the repository the name stands for, `repository`, as
  `owner/name`, and the GitHub App's `installation` id that reaches it.
- `[clients.<client>.apps]`: each name as a key, and the Coolify application's uuid it stands for.
- `[clients.<client>.share]`: the client's share of the server (D-155), `cpu_millicores` and
  `memory_mib`, each a positive whole number. A client with no share listed starts no launch.

A name stands for one resource: a name listed twice, for one client or two, makes the list
unreadable. A list it can't read whole raises `ListError`, naming what's wrong.
"""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.identity_and_secrets.landlord_replies import RESOURCE_NAME

REPOSITORY_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
# A Coolify application's uuid, which Coolify makes of lowercase letters and digits.
APP_ID: Final = RESOURCE_NAME
CLIENT_KEYS: Final = frozenset({"repositories", "apps", "share"})
REPOSITORY_KEYS: Final = frozenset({"repository", "installation"})
SHARE_KEYS: Final = frozenset({"cpu_millicores", "memory_mib"})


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
class Client:
    repositories: Mapping[str, Repository]
    apps: Mapping[str, str]
    share: Share | None = None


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
    names = [name for c in clients.values() for name in [*c.repositories, *c.apps]]
    if len(names) != len(set(names)):
        raise ListError("the list names one resource twice")
    return clients


def _name(name: object, what: str) -> str:
    if not isinstance(name, str) or RESOURCE_NAME.fullmatch(name) is None:
        raise ListError(f"the list names {what} with what isn't a lowercase DNS label")
    return name


def _client(listed: object) -> Client:
    if not isinstance(listed, dict) or not set(listed) <= CLIENT_KEYS:
        raise ListError("a client lists repositories, apps, and a share, and nothing else")
    repositories = listed.get("repositories", {})
    apps = listed.get("apps", {})
    if not isinstance(repositories, dict) or not isinstance(apps, dict):
        raise ListError("a client's repositories and apps are each a table")
    return Client(
        repositories={_name(n, "a repository"): _repository(r) for n, r in repositories.items()},
        apps={_name(n, "an app"): _app(app) for n, app in apps.items()},
        share=_share(listed["share"]) if "share" in listed else None,
    )


def _share(listed: object) -> Share:
    if not isinstance(listed, dict) or set(listed) != SHARE_KEYS:
        raise ListError("a share gives cpu_millicores and memory_mib, and nothing else")
    if any(type(value) is not int or value < 1 for value in listed.values()):
        raise ListError("a share's limits are positive whole numbers")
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
