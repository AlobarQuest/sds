"""The resources the landlord created for each client (D-126), as its journal records them; the
client's list with them; and the share of the server each client uses (D-155).

What the onboarding asks create (`create_asks`) is on the asking client's list for its later asks,
beside what the list file gives (`clients`): an app and a Change Manager among its apps, a database
among its databases. A created resource's record is `{"client", "kind", "uuid", "cpu_millicores",
"memory_mib"}`, its kind one of `KINDS`, and `"asked_at"`, a zoned ISO 8601 time, while its uuid is
null: when Coolify was asked. Its uuid is null from just before the landlord asks Coolify until
Coolify answers: a record left so is a create left unfinished, which Coolify may hold, so it's on no
list and never asked for again; so is a record for a client the list file no longer gives. A record
is written through `client_list`, which refuses one that names what's held already.

A damaged record, one that can't be read or isn't of its shape, is never taken as absent. Its file's
name, which the landlord wrote, gives its client and the resource's name: that client alone is
couldn't check, and the name stays held (`Records`). Where the file's name gives no client, or the
record names another one, whose it is can't be told, so it's `JournalError` for everyone, since
passing over it could let a client exceed its share.

The share a client uses is the limits of its standing launches, of each migration this process is
building or running for it (`Launches.migrating`), of every resource the landlord created for
it, finished or not, and of SDS's own containers that its list gives (`Client.standing`). An app
listed by hand has no limits here, so it isn't counted. A container
counts only when the landlord made it (`is_the_landlords`), so an image's own labels count against
no one; one whose limits' labels aren't whole numbers raises `VendorFailed`, for its client alone.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Final

from sds.identity_and_secrets.landlord_launch import CPU_KEY, MEMORY_KEY
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.landlord.clients import Client
from sds.landlord.journal import CLIENT, CreatedFile, Journal, JournalError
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

KIND: Final = "kind"
UUID: Final = "uuid"
APP: Final = "app"
DATABASE: Final = "database"
CHANGE_MANAGER: Final = "change-manager"
KINDS: Final = frozenset({APP, DATABASE, CHANGE_MANAGER})
ASKED_AT: Final = "asked_at"
RECORD_KEYS: Final = frozenset({CLIENT, KIND, UUID, CPU_KEY, MEMORY_KEY})

# A limit as the landlord labels a container with it.
LIMIT: Final = re.compile(r"[0-9]{1,9}")

type Created = Mapping[str, Mapping[str, Any]]


@dataclass(frozen=True)
class Damaged:
    """A damaged record: the client it's for, and what's wrong with it."""

    client: str
    problem: str


@dataclass(frozen=True)
class Records:
    """The created resources' records, by the landlord's name for each: the whole ones, each of the
    record's shape, and the damaged ones."""

    whole: Created
    damaged: Mapping[str, Damaged]

    def for_client(self, client: str) -> Created:
        """The whole records, for an ask of `client`'s; `JournalError` when one of its own is
        damaged."""
        return self._unless([each for each in self.damaged.values() if each.client == client])

    def for_everyone(self) -> Created:
        """The whole records, for what needs them all; `JournalError` when any is damaged."""
        return self._unless(list(self.damaged.values()))

    def _unless(self, damaged: list[Damaged]) -> Created:
        if damaged:
            raise JournalError("; ".join(each.problem for each in damaged))
        return self.whole


def read_records(journal: Journal) -> Records:
    """Each created resource's record. `JournalError` when they can't be listed, or whose a damaged
    one is can't be told."""
    whole: dict[str, Mapping[str, Any]] = {}
    damaged: dict[str, Damaged] = {}
    for file in journal.created_files():
        name, record = file.name, file.record
        if not is_a_name(name) or not (file.client is None or is_a_name(file.client)):
            raise JournalError("a created resource's record isn't named as the landlord names one")
        if name in whole or name in damaged:
            raise JournalError(f"the landlord holds two records of {name}")
        if record is not None and _is_a_record(record) and file.client in (None, record[CLIENT]):
            whole[name] = record
        else:
            damaged[name] = _damaged(file)
    return Records(whole, damaged)


def _damaged(file: CreatedFile) -> Damaged:
    problem = file.problem or "isn't of its shape"
    if file.client is None:
        raise JournalError(f"the landlord's record of {file.name} {problem}")
    named = (file.record or {}).get(CLIENT)
    if is_a_name(named) and named != file.client:
        raise JournalError(f"the landlord's record of {file.name} names two clients")
    return Damaged(
        file.client, f"the landlord's record of {file.name}, for {file.client}, {problem}"
    )


def created_record(
    client: str,
    kind: str,
    uuid: str | None,
    cpu_millicores: int,
    memory_mib: int,
    asked_at: datetime | None = None,
) -> dict[str, Any]:
    record = {
        CLIENT: client,
        KIND: kind,
        UUID: uuid,
        CPU_KEY: cpu_millicores,
        MEMORY_KEY: memory_mib,
    }
    return record | ({ASKED_AT: asked_at.isoformat()} if asked_at is not None else {})


def asked_at(record: Mapping[str, Any]) -> datetime | None:
    """When Coolify was asked for the unfinished create `record` records, None when it doesn't
    say."""
    given = record.get(ASKED_AT)
    return datetime.fromisoformat(given) if isinstance(given, str) else None


def with_created(clients: Mapping[str, Client], created: Created) -> dict[str, Client]:
    """`clients`, each with the resources that `created` records as finished for it."""
    whole = dict(clients)
    for name, record in created.items():
        if record[UUID] is None or record[CLIENT] not in whole:
            # Unfinished, or for a client no longer listed: on no list, so no ask reaches it.
            continue
        whole[record[CLIENT]] = _with(whole[record[CLIENT]], name, record)
    return whole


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
    migrating = [limits for client, *limits in list(launches.migrating.values()) if client == name]
    cpu = sum(_limit(each, CPU_LABEL) for each in launched)
    memory = sum(_limit(each, MEMORY_LABEL) for each in launched)
    cpu += sum(each.cpu_millicores for each in client.standing.values())
    memory += sum(each.memory_mib for each in client.standing.values())
    cpu += sum(each_cpu for each_cpu, _ in migrating)
    memory += sum(each_memory for _, each_memory in migrating)
    cpu += cpu_millicores + sum(record[CPU_KEY] for record in created)
    memory += memory_mib + sum(record[MEMORY_KEY] for record in created)
    return cpu > share.cpu_millicores or memory > share.memory_mib


def _limit(container: Container, label: str) -> int:
    given = container.labels.get(label, "")
    if LIMIT.fullmatch(given) is None:
        raise VendorFailed("a container's label gives its limit as no whole number")
    return int(given)


def _with(client: Client, name: str, record: Mapping[str, Any]) -> Client:
    if record[KIND] == DATABASE:
        return replace(client, databases={**client.databases, name: record[UUID]})
    return replace(client, apps={**client.apps, name: record[UUID]})


def _is_a_record(record: Mapping[str, Any]) -> bool:
    uuid = record.get(UUID)
    return (
        set(record) - {ASKED_AT} == RECORD_KEYS
        and (ASKED_AT not in record or _is_a_time(record[ASKED_AT]))
        and is_a_name(record[CLIENT])
        and isinstance(record[KIND], str)
        and record[KIND] in KINDS
        and (uuid is None or is_a_name(uuid))
        and all(type(record[key]) is int and record[key] >= 1 for key in (CPU_KEY, MEMORY_KEY))
    )


def _is_a_time(given: object) -> bool:
    if not isinstance(given, str):
        return False
    try:
        return datetime.fromisoformat(given).utcoffset() is not None
    except ValueError:
        # Not swallowed: a time that can't be read makes the record not of its shape, which False
        # says.
        return False
