"""What a takeover refuses before it backs anything up (`take_over`), each with its reason.

- An app or a database that a client already holds, by the landlord's list and its records of what
  it created (`held_twice`): another client's, or this one's, which has nothing to take over.
- One with no running container on this server that can be told is its own. An app that also runs on
  another server is refused too: it's moved by hand first.
- A database whose engine SDS can't back up.

What can't be told, since the list isn't good or a vendor failed, is couldn't check, and nothing is
backed up then either: it's raised as the vendor's own failure, or the list's.
"""

import re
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
# What Coolify labelled a container with before it gave the uuid: its own number, which says nothing
# here. A container that has it alone keeps it until its next deployment.
OLD_APP_LABEL: Final = "coolify.applicationId"
OLD_DATABASE_LABEL: Final = "coolify.databaseId"
# The labels whose value holds an application's uuid on such a container, as its name does.
NAMING_LABELS: Final = (
    "com.docker.compose.project",
    "com.docker.compose.service",
    "coolify.name",
)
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
    """What stands on this server: the app's containers, the networks the hosting puts it on, and
    each database's container, by its uuid."""

    app: tuple[Container, ...]
    networks: tuple[str, ...]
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
    app = _running(docker, APP_LABEL, asked.app) or _running_unnamed(
        docker, OLD_APP_LABEL, APP_LABEL, asked.app
    )
    if not app:
        raise TakeOverRefused(_not_here(f"the app {asked.app}"))
    places = landlord.hosting.app_places(asked.app)
    if len({each.server for each in places}) > 1:
        raise TakeOverRefused("the app runs on another server too; move it by hand first")
    databases = {}
    for uuid in asked.databases:
        engine = landlord.hosting.database_engine(uuid)
        if engine != POSTGRES:
            raise TakeOverRefused(f"SDS can't back up the database {uuid}: its engine is {engine}")
        labelled = _running(docker, DATABASE_LABEL, uuid) or _running_unnamed(
            docker, OLD_DATABASE_LABEL, DATABASE_LABEL, uuid
        )
        found = [each for each in labelled if each.name == uuid]
        if not found:
            raise TakeOverRefused(_not_here(f"the database {uuid}"))
        databases[uuid] = found[0]
    return Standing(tuple(app), tuple(sorted(each.network for each in places)), databases)


def _each(asked: Asked) -> list[tuple[str, str]]:
    databases = [(f"the database {each}", each) for each in asked.databases]
    return [(f"the app {asked.app}", asked.app), *databases]


def _not_here(what: str) -> str:
    return (
        f"{what} has no running container on this server that names it: it's on another one, it's "
        "stopped, or it has to be deployed again to be named"
    )


def _running(docker: ProofDocker, label: str, uuid: str) -> list[Container]:
    found = docker.containers(f"{label}={uuid}")
    if any(each.labels.get(label) != uuid for each in found):
        raise VendorFailed("Docker's list holds a container it wasn't asked for")
    return [each for each in found if _is_running(each)]


def _running_unnamed(docker: ProofDocker, old: str, new: str, uuid: str) -> list[Container]:
    """The containers that have only the `old` label, and hold `uuid` where Coolify puts it."""
    whole = re.compile(rf"(?:.*-)?{re.escape(uuid)}(?:-.*)?")
    return [
        each
        for each in docker.containers(old)
        if new not in each.labels
        and _is_running(each)
        and any(
            whole.fullmatch(name)
            for name in (each.name, *(each.labels.get(label, "") for label in NAMING_LABELS))
        )
    ]


def _is_running(container: Container) -> bool:
    return container.running and container.labels.get(PREVIEW_LABEL, "0") == "0"
