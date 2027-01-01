"""What no two clients may both hold (rule 18), counting the landlord's list and its records of what
it created together, so one client's name never stands for another's resource:

- An app or a database, by its Coolify uuid, one Coolify project, one network's destination, and one
  repository, by its full name as GitHub compares it. One client may name its own twice.
- A landlord's name for a resource or a network, and a public name: each is given once in all, for
  one client or two. A public name that SDS's own containers call on this server
  (`SDS_LANDLORD_SERVED_HERE`), such as the login service's, is no client's.
- A client's record: its name and its uuid are nothing else's, not even its own client's, or an ask
  that takes another kind of resource would reach it.

A server, and the GitHub App that Coolify reaches repositories through, are shared by design. A
record counts whether its create is finished or not, and whether or not its client is still listed:
what it made can still stand. So does each of the two applications that a move to the landlord's
build names (`build_moves`), the one that's stopped and kept too, which a caller gives as `also`:
its client, by its uuid. A client's `databases` come from those records, so they aren't read
from its list.

Each clash names the clients in it, so that it refuses them and no other (`client_list`).
"""

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType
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
# Who holds what SDS's own containers call: no client.
NOBODY: Final = ""
NONE: Final[Mapping[str, str]] = MappingProxyType({})
ONCE_IN_ALL: Final = frozenset({NAME, PUBLIC_NAME})


@dataclass(frozen=True)
class _Held:
    client: str
    what: str
    value: str
    at: str
    # Whether nothing else may hold it, whoever it's for.
    alone: bool = False


@dataclass(frozen=True)
class Clash:
    """One thing held twice: the problem, by the two keys that give it and never by its value, and
    the clients that hold it, listed or not."""

    problem: str
    clients: frozenset[str]


def held_twice(
    clients: Mapping[str, Client],
    created: Created,
    served_here: Collection[str],
    also: Mapping[str, str] = NONE,
) -> tuple[Clash, ...]:
    """Each thing held twice."""
    first: dict[tuple[str, str], _Held] = {}
    clashes = []
    ours = [_Held(NOBODY, PUBLIC_NAME, host, SERVED_HERE) for host in set(served_here)]
    for held in (*ours, *_created(created), *_also(also), *_listed(clients), *_records(clients)):
        before = first.setdefault((held.what, held.value), held)
        # A record comes after everything else, so it's always the later of the two.
        once = held.alone or held.what in ONCE_IN_ALL
        if before is not held and (once or before.client != held.client):
            problem = f"{held.at}: it's the same {held.what} as {before.at}"
            clashes.append(Clash(problem, frozenset({held.client, before.client} - {NOBODY})))
    return tuple(clashes)


def holders_of(
    uuid: str, clients: Mapping[str, Client], created: Created, also: Mapping[str, str] = NONE
) -> frozenset[str]:
    """The clients that hold the app or database `uuid`, as either, or as their record, listed or
    not."""
    held = (*_created(created), *_also(also), *_listed(clients), *_records(clients))
    return frozenset(each.client for each in held if (each.what, each.value) == (RESOURCE, uuid))


def _created(created: Created) -> Iterator[_Held]:
    for name, record in created.items():
        at = f"the landlord's record of {name}, for {record[CLIENT]}"
        yield _Held(record[CLIENT], NAME, name, at)
        if record[UUID] is not None:
            yield _Held(record[CLIENT], RESOURCE, record[UUID], at)


def _also(also: Mapping[str, str]) -> Iterator[_Held]:
    for uuid, client in also.items():
        yield _Held(client, RESOURCE, uuid, f"an app of {client}'s that the landlord moved")


def _listed(clients: Mapping[str, Client]) -> Iterator[_Held]:
    for name, client in clients.items():
        for what, value, key in _of(client):
            yield _Held(name, what, value, f"clients.{name}.{key}")


def _records(clients: Mapping[str, Client]) -> Iterator[_Held]:
    for name, client in clients.items():
        if (record := client.record) is not None:
            at = f"clients.{name}.record"
            yield _Held(name, NAME, record.name, f"{at}.name", alone=True)
            yield _Held(name, RESOURCE, record.uuid, f"{at}.uuid", alone=True)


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
