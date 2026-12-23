"""What no two clients may both hold (rule 18), counting the landlord's list and its records of what
it created together, so one client's name never stands for another's resource:

- An app or a database, by its Coolify uuid, one Coolify project, one network's destination, and one
  repository, by its full name as GitHub compares it. One client may name its own twice.
- A landlord's name for a resource or a network, and a public name: each is given once in all, for
  one client or two. A public name that SDS's own containers call on this server
  (`SDS_LANDLORD_SERVED_HERE`), such as the login service's, is no client's.

A server, and the GitHub App that Coolify reaches repositories through, are shared by design. A
record counts whether its create is finished or not, and whether or not its client is still listed:
what it made can still stand.
"""

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from typing import Final

from sds.landlord.clients import Client
from sds.landlord.created import UUID, Created
from sds.landlord.journal import CLIENT
from sds.landlord.settings import READERS

NAME: Final = "name"
PUBLIC_NAME: Final = "public name"
RESOURCE: Final = "app or database"
PROJECT: Final = "project"
DESTINATION: Final = "destination"
REPOSITORY: Final = "repository"
# The setting whose names are no client's.
SERVED_HERE: Final = READERS["served_here"][0]
ONCE_IN_ALL: Final = frozenset({NAME, PUBLIC_NAME})


@dataclass(frozen=True)
class _Held:
    client: str
    what: str
    value: str
    at: str


def held_twice(
    clients: Mapping[str, Client], created: Created, served_here: Collection[str]
) -> tuple[str, ...]:
    """Each thing held twice, by the two keys that give it and never by its value."""
    first: dict[tuple[str, str], _Held] = {}
    problems = []
    ours = [_Held("", PUBLIC_NAME, host, SERVED_HERE) for host in set(served_here)]
    for held in (*ours, *_created(created), *_listed(clients)):
        before = first.setdefault((held.what, held.value), held)
        if before is not held and (held.what in ONCE_IN_ALL or before.client != held.client):
            problems.append(f"{held.at}: it's the same {held.what} as {before.at}")
    return tuple(problems)


def _created(created: Created) -> Iterator[_Held]:
    for name, record in created.items():
        at = f"the landlord's record of {name}, for {record[CLIENT]}"
        yield _Held(record[CLIENT], NAME, name, at)
        if record[UUID] is not None:
            yield _Held(record[CLIENT], RESOURCE, record[UUID], at)


def _listed(clients: Mapping[str, Client]) -> Iterator[_Held]:
    for name, client in clients.items():
        for what, value, key in _of(client):
            yield _Held(name, what, value, f"clients.{name}.{key}")


def _of(client: Client) -> Iterator[tuple[str, str, str]]:
    """Each thing `client`'s list gives: what it is, its value, and its key."""
    for name, repository in client.repositories.items():
        yield NAME, name, f"repositories.{name}"
        # GitHub compares names without case, and takes one with `.git` after it as the same.
        full_name = repository.full_name.lower().removesuffix(".git")
        yield REPOSITORY, full_name, f"repositories.{name}.repository"
    for name, app in client.apps.items():
        yield NAME, name, f"apps.{name}"
        yield RESOURCE, app, f"apps.{name}"
    if (hosting := client.hosting) is not None:
        yield PROJECT, hosting.project, "hosting.project"
        yield NAME, hosting.apps_network, "hosting.apps_network"
        yield NAME, hosting.instance_network, "hosting.instance_network"
        yield DESTINATION, hosting.apps_destination, "hosting.apps_destination"
        yield DESTINATION, hosting.instance_destination, "hosting.instance_destination"
    for host in client.public_names.change_manager:
        yield PUBLIC_NAME, host, "public_names.change_manager"
    for host in client.public_names.apps:
        yield PUBLIC_NAME, host, "public_names.apps"
