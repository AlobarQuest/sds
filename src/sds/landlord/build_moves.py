"""The record of an app's move from Coolify's build to the landlord's own (`move_build`): its old
application at the hosting, which Coolify builds, and its new one, which runs the landlord's image.

Each is one JSON object in `build-moves/<client>.<name>.json` (`journal`), by the landlord's name
for the app, with exactly these keys:

- `client`, and `app`, the landlord's name for the app, which the file's name gives too;
- `state`, one of `State`;
- `old` and `new`, each application's uuid at the hosting; `new` is null until the hosting gave it;
- `asked_at`, when the hosting was asked to make the new one, null when it wasn't or has answered;
- `named`, the hosting's own name for the new one;
- `stopping`, the one that the hosting was asked to stop, null once it has: a stop is done some time
  after its answer, and one that's still to come would stop an application that was started since;
- `commit`, the one that both run;
- `source`, where the app is built from and the name of its images, as `app_sources` keeps it;
- `domains`, each address the app is served at;
- `cpu_millicores` and `memory_mib`, the limits that each of the two has;
- `started_at` and `changed_at`, zoned ISO 8601 times.

It holds no setting's value (rule 23). A record is checked whole at each read and each write (rule
30). One that isn't of its shape is damaged, and never taken as absent: it's `JournalError` for what
needs that app's.

| State | What it means |
|---|---|
| `moving` | The new one is made and takes over. The old one serves until the new one does |
| `moved` | The new one serves, and the old one is stopped and kept |
| `going_back` | The old one takes over again. The new one serves until the old one does |
| `back` | The old one serves, and the new one, if there is one, is stopped and kept |

In `moved` and `back` the move is at rest, and the landlord's record of the app names the one that
serves. Between them it may name either, and both may run. So then:

- an ask that would change the app is couldn't check (`at_rest`), and never reaches either;
- the client's share holds the app's limits twice (`share`).

An ask holds the app's own lock, a file's, for as long as it takes, shared with the app's other
asks, and looks at the record once it has it. The command holds it alone while it checks the app
and writes the state that stops the asks (`begun_alone`). The two are different processes.

Each of the two applications stays its client's for as long as the record is there, so no list can
give it to another client (`held_apps`, rule 18).
"""

import fcntl
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import Enum
from typing import Any, Final

from sds.identity_and_secrets.landlord_deploy import is_a_commit
from sds.identity_and_secrets.landlord_launch import CPU_KEY, MEMORY_KEY
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.landlord.app_sources import OwnApp, is_a_source, own_from
from sds.landlord.coolify_replies import A_NAME, DOMAIN
from sds.landlord.created import is_a_time
from sds.landlord.journal import CLIENT, Journal, JournalError, RecordFile

UNDER_WAY: Final = (
    "the app's move to the landlord's build, or its way back, isn't done: ask again once it is"
)
ASKED: Final = "an ask of the app is under way; run it again once that ends"


class State(Enum):
    MOVING = "moving"
    MOVED = "moved"
    GOING_BACK = "going_back"
    BACK = "back"


STATES: Final = frozenset(each.value for each in State)
AT_REST: Final = frozenset({State.MOVED, State.BACK})


@dataclass(frozen=True)
class BuildMove:
    """One move, as its record gives it."""

    record: Mapping[str, Any] = field(repr=False)

    @property
    def client(self) -> str:
        return self.record[CLIENT]

    @property
    def app(self) -> str:
        return self.record["app"]

    @property
    def state(self) -> State:
        return State(self.record["state"])

    @property
    def is_at_rest(self) -> bool:
        return self.state in AT_REST

    @property
    def old(self) -> str:
        return self.record["old"]

    @property
    def new(self) -> str | None:
        return self.record["new"]

    @property
    def asked_at(self) -> datetime | None:
        given = self.record["asked_at"]
        return None if given is None else datetime.fromisoformat(given)

    @property
    def stopping(self) -> str | None:
        return self.record["stopping"]

    @property
    def commit(self) -> str:
        return self.record["commit"]

    @property
    def domains(self) -> tuple[str, ...]:
        return tuple(self.record["domains"])

    @property
    def limits(self) -> tuple[int, int]:
        return self.record[CPU_KEY], self.record[MEMORY_KEY]

    def own(self, new: str) -> OwnApp:
        """The new application, `new`, as an app the landlord builds."""
        return own_from(self.client, self.app, new, self.record["source"])


class AskUnderWay(Exception):
    """An ask of the app holds its lock."""


class MoveUnderWay(JournalError):
    """The app's move, or its way back, isn't at rest, so which application an ask of the app should
    reach can't be told."""


def read_build_moves(journal: Journal) -> tuple[list[BuildMove], dict[str, str]]:
    """Each whole record; and what's wrong with each damaged one, by its file's name without its
    ending. `JournalError` when they can't be listed."""
    whole, damaged = [], {}
    for file in journal.build_move_files():
        if wrong := _wrong_with(file):
            damaged[file.stem] = (
                f"the record of a move to the landlord's build, {file.stem}, {wrong}"
            )
        else:
            whole.append(BuildMove(file.record or {}))
    return whole, damaged


def build_moves_of(journal: Journal, client: str) -> list[BuildMove]:
    """`client`'s, or `JournalError` when one that is or may be its own is damaged."""
    whole, damaged = read_build_moves(journal)
    for stem, problem in damaged.items():
        whose, dot, _ = stem.partition(".")
        if not dot or whose == client:
            raise JournalError(problem)
    return [each for each in whole if each.client == client]


def build_move_of(journal: Journal, client: str, app: str) -> BuildMove | None:
    """The one of `client`'s app named `app`, or None when it was never moved. `JournalError` when
    it's damaged."""
    whole, damaged = read_build_moves(journal)
    if problem := damaged.get(f"{client}.{app}"):
        raise JournalError(problem)
    return next((each for each in whole if (each.client, each.app) == (client, app)), None)


def held_apps(journal: Journal) -> dict[str, str]:
    """The client of each application that a whole record names, by its uuid. What a damaged one
    names can't be told (`check_none_damaged`)."""
    whole, _ = read_build_moves(journal)
    return {uuid: each.client for each in whole for uuid in (each.old, each.new) if uuid}


def check_none_damaged(journal: Journal) -> None:
    """`JournalError` while a record is damaged: a new list could give what it names to another."""
    _, damaged = read_build_moves(journal)
    if damaged:
        raise JournalError("; ".join(damaged.values()))


def write_build_move(journal: Journal, now: datetime, record: Mapping[str, Any]) -> BuildMove:
    """Writes the record whole, changed `now`; what it's now. One that isn't of its shape is never
    written."""
    changed = {**record, "changed_at": now.isoformat()}
    client, app = str(changed.get(CLIENT)), str(changed.get("app"))
    if wrong := _wrong_with(RecordFile(app, client, changed)):
        raise JournalError(
            f"the record of a move to the landlord's build can't be written: {wrong}"
        )
    journal.write_build_move(client, app, changed)
    return BuildMove(changed)


@contextmanager
def at_rest(journal: Journal, client: str, app: str) -> Iterator[None]:
    """Keeps the move of `client`'s app named `app` from starting, or from going back, while an ask
    of it goes on. `MoveUnderWay` when it's under way, and `JournalError` when it can't be read."""
    with journal.build_move_lock(client, app) as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        found = build_move_of(journal, client, app)
        if found is not None and not found.is_at_rest:
            raise MoveUnderWay(UNDER_WAY)
        yield


@contextmanager
def begun_alone(journal: Journal, client: str, app: str) -> Iterator[None]:
    """Keeps every ask of the app waiting, until its move's record says that it's under way;
    `AskUnderWay` while one goes on."""
    with journal.build_move_lock(client, app) as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AskUnderWay(ASKED) from None
        yield


def with_state(move: BuildMove, state: State, **changed: Any) -> BuildMove:
    """`move` in `state`, with `changed` in place of its values, not yet written."""
    return replace(move, record={**move.record, **changed, "state": state.value})


def _wrong_with(file: RecordFile) -> str | None:
    """Why the file's record isn't one to act on, giving no value of it; None when it is."""
    record = file.record
    if record is None:
        return file.problem
    if any(key not in RECORD for key in record):
        return "has a key that nothing declares"
    if wrong := [key for key, fits in RECORD.items() if key not in record or not fits(record[key])]:
        return f"gives {', '.join(wrong)} missing, or not of its shape"
    if (record[CLIENT], record["app"]) != (file.client, file.name):
        return "is named for another client or app"
    if record["old"] == record["new"]:
        return "gives one application as both"
    if record["new"] is None and record["state"] == State.MOVED.value:
        return "gives no new application for an app that has moved"
    return None


def _or_none(fits: Callable[[Any], bool]) -> Callable[[Any], bool]:
    return lambda given: given is None or fits(given)


def _is_a_hostings_name(given: object) -> bool:
    return isinstance(given, str) and A_NAME.fullmatch(given) is not None


def _are_domains(given: object) -> bool:
    return (
        isinstance(given, list)
        and bool(given)
        and all(isinstance(each, str) and DOMAIN.fullmatch(each) for each in given)
    )


def _is_a_limit(given: object) -> bool:
    return type(given) is int and given >= 1


RECORD: Final[Mapping[str, Callable[[Any], bool]]] = {
    CLIENT: is_a_name,
    "app": is_a_name,
    "state": lambda given: isinstance(given, str) and given in STATES,
    "old": is_a_name,
    "new": _or_none(is_a_name),
    "asked_at": _or_none(is_a_time),
    "named": _is_a_hostings_name,
    "stopping": _or_none(is_a_name),
    "commit": is_a_commit,
    "source": lambda given: isinstance(given, dict) and is_a_source(given),
    "domains": _are_domains,
    CPU_KEY: _is_a_limit,
    MEMORY_KEY: _is_a_limit,
    "started_at": is_a_time,
    "changed_at": is_a_time,
}
