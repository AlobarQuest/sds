"""Whose live database a container holds, by the landlord's list and its records of what it created:
what a restore checks before it writes to one (`restore`).

A container is asked for by its name or by an id Docker gives it, so Docker is asked for its name:
Coolify names a database's container by the database's uuid, which is what the list holds.
"""

from collections.abc import Iterator, Mapping
from typing import Protocol

from sds.landlord.clients import Client
from sds.landlord.vendors import Container, RestoringDocker, VendorFailed


class InspectingDocker(RestoringDocker, Protocol):
    """What a restore needs of Docker, with the look at the container it's given."""

    def inspect(self, name: str) -> Container | None:
        """The container named `name`, or None when there's none."""
        ...


def live_database(
    clients: Mapping[str, Client], docker: InspectingDocker, container: str
) -> str | None:
    """Whose live record or database `container` holds, in words, or None when it's no client's on
    the list. One that isn't there is `VendorFailed`."""
    found = docker.inspect(container)
    if found is None:
        raise VendorFailed("Docker has no such container")
    live = dict(_live(clients))
    return live.get(container) or live.get(found.name)


def _live(clients: Mapping[str, Client]) -> Iterator[tuple[str, str]]:
    """Each live database's uuid, and whose it is."""
    for name, client in clients.items():
        for database, uuid in client.databases.items():
            yield uuid, f"{name}'s database {database}"
        if client.record is not None:
            yield client.record.uuid, f"{name}'s live record"
