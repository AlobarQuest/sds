"""What each of SDS's containers that the landlord runs was created from: its own, and each listed
client's instance and Change Manager. Each is found by its name, as the one container of that name
that runs:

- the landlord's by Coolify's name for a service's, `landlord-` and the service's uuid;
- an instance's by the one the server kit fixes (`instances_container`);
- a Change Manager's by its application's uuid, which the landlord's record of its create gives.

A part with no such container, or whose image isn't named by its digest, has a reason in place of a
digest: it's never taken as up to date.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from sds.checks.release_list import CHANGE_MANAGER, INSTANCE, LANDLORD
from sds.landlord import created
from sds.landlord.client_list import ClientList
from sds.landlord.clients import ListError, instances_container
from sds.landlord.created import Records, read_records
from sds.landlord.journal import CLIENT, Journal, JournalError
from sds.landlord.place_secret import apps_container
from sds.landlord.vendors import Docker, VendorFailed

LANDLORDS_PREFIX: Final = "landlord-"
# A client may be named `landlord` too.
A_CLIENTS: Final = instances_container("landlord")
PINNED: Final = re.compile(r"[^@\s]+@(?P<digest>sha256:[0-9a-f]{64})")
THE_LANDLORD: Final = "the landlord"
# The part that stands for every client's when which they are isn't known.
THE_CLIENTS: Final = "the clients' parts"


@dataclass(frozen=True)
class Part:
    """One part, by its name, the one of SDS's images it runs (`release_list.IMAGES`), and the
    digest it was created from; or None, with the reason."""

    name: str
    image: str
    digest: str | None
    reason: str = ""


def running_parts(docker: Docker, clients: ClientList, journal: Journal) -> list[Part]:
    parts = [_part(docker, THE_LANDLORD, LANDLORD, lambda: _landlords_container(docker))]
    try:
        names, records = sorted(clients.read()), read_records(journal)
    except (ListError, JournalError) as error:
        # Not swallowed: which clients there are couldn't be checked, which this part says.
        return [*parts, Part(THE_CLIENTS, "", None, str(error))]
    for client in names:
        manager = _change_managers_container(docker, records, client)
        parts += [
            _part(docker, f"{client}'s instance", INSTANCE, _named(instances_container(client))),
            _part(docker, f"{client}'s Change Manager", CHANGE_MANAGER, manager),
        ]
    return parts


def _part(docker: Docker, name: str, image: str, container: Callable[[], str]) -> Part:
    try:
        found = docker.inspect(container())
    except (VendorFailed, JournalError) as error:
        # Not swallowed: the part couldn't be checked, with the reason, which holds no secret.
        return Part(name, image, None, str(error))
    if found is None or not found.running:
        return Part(name, image, None, "its container isn't running")
    pinned = PINNED.fullmatch(found.image)
    if pinned is None:
        return Part(name, image, None, "its container's image isn't named by a digest")
    return Part(name, image, pinned["digest"])


def _named(container: str) -> Callable[[], str]:
    return lambda: container


def _landlords_container(docker: Docker) -> str:
    named = docker.running_named(LANDLORDS_PREFIX)
    # Coolify's uuids have no hyphen.
    found = [each for each in named if each.name != A_CLIENTS and each.name.count("-") == 1]
    if len(found) != 1:
        raise VendorFailed(f"{len(found)} running containers are named as the landlord's, not one")
    return found[0].name


def _change_managers_container(docker: Docker, records: Records, client: str) -> Callable[[], str]:
    def container() -> str:
        uuids = [
            each[created.UUID]
            for each in records.for_client(client).values()
            if (each[CLIENT], each[created.KIND]) == (client, created.CHANGE_MANAGER)
        ]
        if len(uuids) != 1 or uuids[0] is None:
            raise VendorFailed("the landlord has no record of the one it created")
        return apps_container(docker, uuids[0])

    return container
