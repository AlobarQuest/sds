"""The record of a takeover's move: an app that already ran, and its databases, going from the
hosting's shared network to the client's own. `hold_moves` holds the networks each record names.
`move_records` writes them, for the command that moves an app and puts it back (`move_app`).

Each is one JSON object in `moves/<client>.<app uuid>.json` (`journal`), with exactly these keys:

- `client`, and `app`, the application's uuid, which the file's name gives too;
- `state`, one of `State`;
- `list_fingerprint` and `proposal_fingerprint`, each a SHA-256: the takeover's list, and what the
  client approved; and `commit`, the one the app is moved at;
- `started_at` and `changed_at`, zoned ISO 8601 times;
- `apps_network`, the client's own network for its apps, as the landlord's list gives it;
- `resources`: the one app and each of its databases, each with its `kind`, the landlord's `name`
  for it, its `uuid`, the network it `leaves`, which is no client's, and its limits,
  `cpu_millicores` and `memory_mib`;
- `old_containers`: Docker's full id of each of the app's containers from before the move. An id is
  never used again, and a name can be;
- `before`: what a put-back needs of how it was, which `move_records` states. Nothing here reads it,
  so a bad one never stops the hold. It holds no secret, and no reason or log line gives anything of
  it (rule 23).

A record is checked whole at each read (rule 30). One that isn't so is damaged: nothing is held for
it, and `Moves.damaged` says why. So is one that names an app or a database that another client
holds, by the landlord's list, its records of what it created or moved to its own build
(`held_twice`), or a move of its own; or one that names a client's own record (rule 18). One
client's damaged record never stops another's hold. But what a damaged one names can't be told, and
it may be an app that still needs a database on the hosting's network. So until it's mended no
database of its client's leaves that network, and none of anyone's does when it names no client on
the list (`Moves.leaves`).
"""

import fcntl
import re
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Final

from sds.identity_and_secrets.landlord_deploy import is_a_commit
from sds.identity_and_secrets.landlord_launch import CPU_KEY, MEMORY_KEY
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.landlord.build_moves import held_apps
from sds.landlord.client_list import ClientList, Clients
from sds.landlord.clients import ListError
from sds.landlord.coolify_replies import NETWORK
from sds.landlord.created import APP, DATABASE, Created, is_a_time, read_records
from sds.landlord.held_twice import holders_of
from sds.landlord.journal import CLIENT, Journal, JournalError, RecordFile
from sds.landlord.state_files import MOVES_LOCK

SHA256: Final = re.compile(r"[0-9a-f]{64}")


class State(Enum):
    PREPARED = "prepared"
    MOVING = "moving"
    MOVED = "moved"
    PUTTING_BACK = "putting_back"
    PUT_BACK = "put_back"


STATES: Final = frozenset(each.value for each in State)
HOLDING: Final = frozenset({State.MOVING, State.MOVED, State.PUTTING_BACK})


@dataclass(frozen=True)
class Resource:
    kind: str
    uuid: str
    leaves: str


@dataclass(frozen=True)
class Move:
    """What a move's record says to hold, and `record`, the whole of it, as it was checked."""

    client: str
    app: str
    state: State
    apps_network: str
    resources: tuple[Resource, ...]
    old_containers: frozenset[str]
    record: Mapping[str, Any] = field(default_factory=dict, repr=False)

    @property
    def holds(self) -> bool:
        return self.state in HOLDING

    def joins(self, resource: Resource) -> bool:
        """Whether the resource's containers are put on the client's network. An app that's being
        put back is left alone."""
        return self.holds and (resource.kind == DATABASE or self.state is not State.PUTTING_BACK)

    def leaves(self, resource: Resource) -> bool:
        """Whether they're taken off the hosting's too. A database stays on both until the app has
        moved, and while it's put back, since the app's containers may be on either."""
        return self.joins(resource) and (resource.kind == APP or self.state is State.MOVED)

    def is_old(self, container: str) -> bool:
        """Whether the app's container with the id `container` is one from before the move, which
        keeps serving where it is until the app has moved."""
        return self.state is State.MOVING and container in self.old_containers

    @property
    def holds_the_app(self) -> bool:
        return any(each.kind == APP and self.joins(each) for each in self.resources)


@dataclass(frozen=True)
class Moves:
    """The whole records, what's wrong with each damaged one, and the clients the damaged ones are
    for, None among them for one that names no client on the list."""

    whole: tuple[Move, ...] = ()
    damaged: tuple[str, ...] = ()
    damaged_for: frozenset[str | None] = frozenset()

    @property
    def held(self) -> tuple[Move, ...]:
        return tuple(each for each in self.whole if each.holds)

    def is_unsure_of(self, client: str) -> bool:
        """Whether a damaged record is, or may be, one of `client`'s."""
        return bool({client, None} & self.damaged_for)

    def leaves(self, resource: Resource) -> bool:
        """Whether every record that names the resource takes its containers off the hosting's
        network: two of a client's apps may share a database, and one may still need it there. A
        damaged record may be that one's, so a database stays while its client may have one."""
        naming = [
            (move, each)
            for move in self.whole
            for each in move.resources
            if each.uuid == resource.uuid
        ]
        if resource.kind == DATABASE and any(self.is_unsure_of(move.client) for move, _ in naming):
            return False
        return all(move.leaves(each) for move, each in naming)


class DamagedRecord(Exception):
    """The record isn't one to act on. The message says why, and gives no value of it."""


def is_a_sha256(given: object) -> bool:
    """Whether `given` is 64 lowercase hex characters: a fingerprint, or Docker's full id."""
    return isinstance(given, str) and SHA256.fullmatch(given) is not None


@contextmanager
def moves_held(state: Path) -> Iterator[None]:
    """Holds the one lock on the moves' records, a file's, since the landlord and the command that
    moves an app are two processes. The list's own lock is taken inside it, never the other way
    around."""
    try:
        lock = (state / MOVES_LOCK).open("a")
    except OSError as error:
        raise JournalError(f"the moves' lock can't be opened: {type(error).__name__}") from None
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def read_moves(journal: Journal, clients: ClientList) -> Moves:
    """Each move's record, for a caller that holds `moves_held`. `JournalError` or `ListError` when
    the records, or who holds what, can't be read at all."""
    files = journal.move_files()
    if not files:
        return Moves()
    listed, created = clients.read(), read_records(journal).whole
    also = held_apps(journal)
    whole: list[tuple[str, Move]] = []
    damaged: list[str] = []
    damaged_for: set[str | None] = set()
    for file in files:
        named = f"the move's record {file.stem}"
        try:
            whole.append((named, judged(file, listed, created, also)))
        except (DamagedRecord, ListError) as error:
            # Not swallowed: nothing is held for it, and the holder says why.
            damaged.append(f"{named}: {error}")
            damaged_for |= _whose(file, frozenset(listed))
    apart = []
    for named, move in whole:
        if _another_clients_names(move, [each for _, each in whole]):
            damaged.append(f"{named}: another client's move names its app or a database of it")
            damaged_for.add(move.client)
        else:
            apart.append(move)
    return Moves(tuple(apart), tuple(damaged), frozenset(damaged_for))


def _whose(file: RecordFile, listed: frozenset[str]) -> set[str | None]:
    """The clients a damaged record is for: the one its file's name gives, None when that's no
    client on the list, and any other its content gives."""
    named = (file.record or {}).get(CLIENT)
    inside = {named} if isinstance(named, str) and named in listed else set()
    return inside | {file.client if file.client in listed else None}


def _another_clients_names(move: Move, moves: list[Move]) -> bool:
    uuids = {each.uuid for each in move.resources}
    return any(
        other.client != move.client and uuids & {each.uuid for each in other.resources}
        for other in moves
    )


def judged(file: RecordFile, clients: Clients, created: Created, also: Mapping[str, str]) -> Move:
    """The move the record gives, or `DamagedRecord`: what a reader makes of it, and so what it's
    checked by before it's written too."""
    if file.record is None:
        raise DamagedRecord(file.problem)
    record = _of_its_shape(file.record, RECORD)
    if (record["client"], record["app"]) != (file.client, file.name):
        raise DamagedRecord("its file is named for another client or app")
    given = [_of_its_shape(each, RESOURCE) for each in record["resources"]]
    if [each["uuid"] for each in given if each["kind"] == APP] != [record["app"]]:
        raise DamagedRecord("resources: they don't give its one app")
    for key in ("uuid", "name"):
        _once_each([each[key] for each in given], f"resources: a {key}")
    _once_each(record["old_containers"], "old_containers: one")
    resources = [Resource(each["kind"], each["uuid"], each["leaves"]) for each in given]
    move = Move(
        client=record["client"],
        app=record["app"],
        state=State(record["state"]),
        apps_network=record["apps_network"],
        # The databases first: the app needs them once it's on the client's network.
        resources=tuple(sorted(resources, key=lambda each: each.kind == APP)),
        old_containers=frozenset(record["old_containers"]),
        record=record,
    )
    _check_whose(move, clients, created, also)
    return move


def _check_whose(move: Move, clients: Clients, created: Created, also: Mapping[str, str]) -> None:
    """Raises unless the networks and the resources are ones that the move's client may have so."""
    if move.client not in clients:
        raise DamagedRecord("the landlord's list doesn't name its client")
    hosting = clients[move.client].hosting
    if hosting is None or hosting.apps_network != move.apps_network:
        raise DamagedRecord("apps_network: it isn't its client's own")
    hostings = [each.hosting for each in clients.values() if each.hosting is not None]
    networks = {network for each in hostings for network in each.networks()}
    records = {each.record.uuid for each in clients.values() if each.record is not None}
    for resource in move.resources:
        if resource.leaves in networks:
            raise DamagedRecord("leaves: it's a client's network")
        if holders_of(resource.uuid, clients, created, also) - {move.client}:
            raise DamagedRecord("another client holds its app or a database of it")
        if resource.uuid in records:
            raise DamagedRecord("it names a client's own record")


def _of_its_shape(given: object, shape: Mapping[str, Callable[[Any], bool]]) -> dict[str, Any]:
    """`given`, once it has exactly the keys of `shape`, each value of its own."""
    if not isinstance(given, dict):
        raise DamagedRecord("resources: one isn't an object")
    if any(key not in shape for key in given):
        raise DamagedRecord("it has a key that nothing declares")
    if wrong := [key for key, fits in shape.items() if key not in given or not fits(given[key])]:
        raise DamagedRecord(f"{', '.join(wrong)}: missing, or not of its shape")
    return given


def _once_each(given: list[str], what: str) -> None:
    if len(set(given)) != len(given):
        raise DamagedRecord(f"{what} is given twice")


def _one_of(values: frozenset[str]) -> Callable[[Any], bool]:
    return lambda given: isinstance(given, str) and given in values


def _is_a_network(given: object) -> bool:
    return isinstance(given, str) and NETWORK.fullmatch(given) is not None


def _is_a_limit(given: object) -> bool:
    return type(given) is int and given >= 1


RECORD: Final[Mapping[str, Callable[[Any], bool]]] = {
    "client": is_a_name,
    "app": is_a_name,
    "state": _one_of(STATES),
    "list_fingerprint": is_a_sha256,
    "proposal_fingerprint": is_a_sha256,
    "commit": is_a_commit,
    "started_at": is_a_time,
    "changed_at": is_a_time,
    "apps_network": is_a_name,
    "resources": lambda given: isinstance(given, list),
    "old_containers": lambda given: isinstance(given, list) and all(map(is_a_sha256, given)),
    "before": lambda given: isinstance(given, dict),
}
RESOURCE: Final[Mapping[str, Callable[[Any], bool]]] = {
    "kind": _one_of(frozenset({APP, DATABASE})),
    "name": is_a_name,
    "uuid": is_a_name,
    "leaves": _is_a_network,
    CPU_KEY: _is_a_limit,
    MEMORY_KEY: _is_a_limit,
}
