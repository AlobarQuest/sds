"""What a takeover refuses before it backs anything up (`take_over`), each with its reason.

- An app or a database that a client already holds, by the landlord's list and its records of what
  it created (`held_twice`): another client's, or this one's, which has nothing to take over.
- One with no running container on this server. An app that also runs on another server is refused
  too: it's moved by hand first.
- A database whose engine SDS can't back up.

What can't be told, since the list isn't good or a vendor failed, is couldn't check, and nothing is
backed up then either: it's raised as the vendor's own failure, or the list's.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Final

from sds.checks.result import Answer
from sds.landlord.asks import Landlord
from sds.landlord.backups import POSTGRES
from sds.landlord.clients import ListError
from sds.landlord.created import read_records
from sds.landlord.docker_proof import ProofDocker
from sds.landlord.held_twice import holders_of
from sds.landlord.vendors import Container, VendorFailed

# How Coolify labels each container of an application's or a database's, with its uuid.
APP_LABEL: Final = "coolify.applicationUuid"
DATABASE_LABEL: Final = "coolify.databaseUuid"
# The label of a preview's container, `0` for the application itself.
PREVIEW_LABEL: Final = "coolify.pullRequestId"


class TakeOverRefused(Exception):
    """SDS doesn't take this over. The message says why."""


@dataclass(frozen=True)
class Asked:
    """What a person asked about: `client`, and the uuids Coolify gives the app and each of its
    databases."""

    client: str
    app: str
    databases: tuple[str, ...]


@dataclass(frozen=True)
class Standing:
    """What stands on this server: the app's containers, and each database's, by its uuid."""

    app: tuple[Container, ...]
    databases: dict[str, Container]


def check_list(landlord: Landlord, asked: Asked) -> None:
    """Refuses what a client holds already."""
    in_place = landlord.clients.in_place()
    if in_place.answer is not Answer.PASSED:
        raise ListError(f"the landlord's list can't say who holds what: {in_place.reason}")
    clients = landlord.clients.read()
    if asked.client not in clients:
        raise TakeOverRefused("the landlord's list doesn't name the client")
    created = read_records(landlord.launches.journal).for_everyone()
    for what, uuid in _each(asked):
        holders = holders_of(uuid, clients, created)
        if holders - {asked.client}:
            raise TakeOverRefused(f"{what} is another client's")
        if holders:
            raise TakeOverRefused(f"{what} is already on this client's list")


def standing_here(landlord: Landlord, docker: ProofDocker, asked: Asked) -> Standing:
    """What of it runs on this server; it refuses what doesn't, and an engine SDS can't back up."""
    app = _running(docker, APP_LABEL, asked.app)
    if not app:
        raise TakeOverRefused(_not_here(f"the app {asked.app}"))
    databases = {}
    for uuid in asked.databases:
        engine = landlord.hosting.database_engine(uuid)
        if engine != POSTGRES:
            raise TakeOverRefused(f"SDS can't back up the database {uuid}: its engine is {engine}")
        found = [each for each in _running(docker, DATABASE_LABEL, uuid) if each.name == uuid]
        if not found:
            raise TakeOverRefused(_not_here(f"the database {uuid}"))
        databases[uuid] = found[0]
    return Standing(tuple(app), databases)


def check_one_server(servers: Collection[str]) -> None:
    if len(set(servers)) > 1:
        raise TakeOverRefused("the app runs on another server too; move it by hand first")


def _each(asked: Asked) -> list[tuple[str, str]]:
    databases = [(f"the database {each}", each) for each in asked.databases]
    return [(f"the app {asked.app}", asked.app), *databases]


def _not_here(what: str) -> str:
    return f"{what} has no running container on this server: it's on another one, or it's stopped"


def _running(docker: ProofDocker, label: str, uuid: str) -> list[Container]:
    found = docker.containers(f"{label}={uuid}")
    if any(each.labels.get(label) != uuid for each in found):
        raise VendorFailed("Docker's list holds a container it wasn't asked for")
    return [each for each in found if each.running and each.labels.get(PREVIEW_LABEL, "0") == "0"]
