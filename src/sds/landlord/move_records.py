"""Writes the record of a takeover's move (`moves` states it), for the one command that moves an app
and puts it back (`move_app`), and says what its `before` holds.

`before` is what the hosting and Docker gave just before the first change:

- `pin`: the commit the hosting was set to deploy, or a name for the branch's head;
- `containers`: the networks of the app's container and of each database's, by Docker's id;
- `limits`: the CPU and memory limits of each, by its uuid.

It holds no setting's value, no address, and no label (rule 23).

A record is judged as its readers judge one before it's written, so none is written that they would
take as damaged. Each read and each write holds the records' one lock, and no longer.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from sds.identity_and_secrets.landlord_launch import CPU_KEY, MEMORY_KEY
from sds.landlord.build_moves import held_apps
from sds.landlord.client_list import ClientList
from sds.landlord.coolify_setups import is_a_pin
from sds.landlord.created import read_records
from sds.landlord.journal import Journal, JournalError, RecordFile
from sds.landlord.moves import DamagedRecord, Move, Moves, State, judged, moves_held, read_moves
from sds.landlord.setups import Limits

PIN: Final = "pin"
CONTAINERS: Final = "containers"
LIMITS: Final = "limits"


@dataclass(frozen=True)
class Before:
    pin: str
    containers: Mapping[str, tuple[str, ...]]
    limits: Mapping[str, Limits]

    def as_kept(self) -> dict[str, Any]:
        return {
            PIN: self.pin,
            CONTAINERS: {each: list(networks) for each, networks in self.containers.items()},
            LIMITS: {uuid: as_kept(limits) for uuid, limits in self.limits.items()},
        }


def as_kept(limits: Limits) -> dict[str, int]:
    return {CPU_KEY: limits.cpu_millicores, MEMORY_KEY: limits.memory_mib}


def pin_before(move: Move) -> str:
    """What the hosting was set to deploy before the move, or `JournalError`."""
    pin = move.record["before"].get(PIN)
    if not isinstance(pin, str) or not is_a_pin(pin):
        raise JournalError("the move's record doesn't say which commit the app was set to deploy")
    return pin


@dataclass(frozen=True)
class MoveRecords:
    state: Path
    clients: ClientList
    journal: Journal
    now: Callable[[], datetime]

    def read(self) -> Moves:
        with moves_held(self.state):
            return read_moves(self.journal, self.clients)

    def write(self, state: State, record: Mapping[str, Any]) -> Move:
        """Puts `record` in place, at `state` and changed now; the move as its readers have it."""
        given = {**record, "state": state.value, "changed_at": self.now().isoformat()}
        client, app = given["client"], given["app"]
        with moves_held(self.state):
            created = read_records(self.journal).whole
            try:
                file = RecordFile(name=app, client=client, record=given)
                move = judged(file, self.clients.read(), created, held_apps(self.journal))
            except DamagedRecord as error:
                raise JournalError(f"the move can't be recorded: {error}") from None
            self.journal.write_move(client, app, given)
        return move
