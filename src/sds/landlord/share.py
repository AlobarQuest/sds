"""The share of the server each client uses (D-155).

The share a client uses is the limits of its standing launches, of each migration this process is
building or running for it (`Launches.migrating`), of every resource the landlord created for
it, finished or not, and of SDS's own containers that its list gives (`Client.standing`). An app
that's being moved to the landlord's build, or back, counts twice, since both of its applications
may run (`build_moves`); at rest the one that's stopped counts for nothing. An app listed by hand
has no limits here, so it isn't counted. A container counts only when the landlord made it
(`is_the_landlords`), so an image's own labels count against no one; one whose limits' labels aren't
whole numbers raises `VendorFailed`, for its client alone.
"""

import re
from typing import Final

from sds.identity_and_secrets.landlord_launch import CPU_KEY, MEMORY_KEY
from sds.landlord.build_moves import build_moves_of
from sds.landlord.clients import Client
from sds.landlord.created import read_records
from sds.landlord.journal import CLIENT
from sds.landlord.launches import (
    CLIENT_LABEL,
    CPU_LABEL,
    KIND_PROBE,
    LABEL,
    MEMORY_LABEL,
    Launches,
    is_the_landlords,
)
from sds.landlord.vendors import Container, VendorFailed

# A limit as the landlord labels a container with it.
LIMIT: Final = re.compile(r"[0-9]{1,9}")


def is_over_share(
    launches: Launches, name: str, client: Client, cpu_millicores: int, memory_mib: int
) -> bool:
    """Whether `cpu_millicores` and `memory_mib` more would take the client `name`, listed as
    `client`, past its share; a client with no share is past it.

    A migration this landlord is running counts from `launches.migrating`, whose limits hold from
    the build on; one left from before a restart counts from its container's labels."""
    share = client.share
    if share is None:
        return True
    launched = [
        each
        for each in launches.docker.containers(LABEL)
        if is_the_landlords(each)
        and each.labels[LABEL] != KIND_PROBE
        and each.labels.get(CLIENT_LABEL) == name
        and each.name not in launches.migrating
    ]
    records = read_records(launches.journal).for_client(name)
    created = [r for r in records.values() if r[CLIENT] == name]
    beside = [e.limits for e in build_moves_of(launches.journal, name) if not e.is_at_rest]
    migrating = [limits for client, *limits in list(launches.migrating.values()) if client == name]
    cpu = sum(_limit(each, CPU_LABEL) for each in launched)
    memory = sum(_limit(each, MEMORY_LABEL) for each in launched)
    cpu += sum(each.cpu_millicores for each in client.standing.values())
    memory += sum(each.memory_mib for each in client.standing.values())
    cpu += sum(each_cpu for each_cpu, _ in (*beside, *migrating))
    memory += sum(each_memory for _, each_memory in (*beside, *migrating))
    cpu += cpu_millicores + sum(record[CPU_KEY] for record in created)
    memory += memory_mib + sum(record[MEMORY_KEY] for record in created)
    return cpu > share.cpu_millicores or memory > share.memory_mib


def _limit(container: Container, label: str) -> int:
    given = container.labels.get(label, "")
    if LIMIT.fullmatch(given) is None:
        raise VendorFailed("a container's label gives its limit as no whole number")
    return int(given)
