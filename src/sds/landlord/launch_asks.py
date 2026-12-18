"""The six launch asks, each checked against its contract before use (rule 30), the instance's
caller's contract being the authority (`landlord_launch`, `landlord_launch_run`,
`landlord_launch_read`, and `landlord_launch_write`):

- Start (`launch_start`): `200` the launch, `410` one that has ended.
- Run and write (`launch_steps`): `202` while a step runs, `200` once done, `409` a refused path.
- Read (`launch_read`): `200` the changed files, `202` while a step runs.
- Close: every network the launch is on is disconnected, and its own removed, for good (D-164).
- Remove: the launch's container and network are removed, and it's recorded as ended.

A body not of its ask's contract is `400`. Each ask but the start acts only on a launch the
landlord created for the asking client, by its own labels; any other name is the one refusal, and
a launch that has ended or expired is gone, `410` (rule 18). A list, a record, or a vendor that
fails is `503`, with the reason logged, never done.
"""

import base64
import binascii
from collections.abc import Callable
from typing import Any, Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import (
    LAUNCH_KEY,
    REMOVE_PATH,
    REMOVE_STATUS,
    START_KEYS,
    START_PATH,
    TIME_LIMIT_KEY,
    StartAsk,
)
from sds.identity_and_secrets.landlord_launch_read import (
    CONTENT_KEY,
    FILES_KEY,
    HELD_KEYS,
    MODE_KEY,
    MOST_FILE_BYTES,
    PATH_KEY,
    READ_PATH,
    REMOVED_KEY,
    REMOVED_KEYS,
)
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSE_PATH,
    CLOSED_STATUS,
    COMMAND_KEY,
    RUN_KEYS,
    RUN_PATH,
    STEP_KEY,
    RunAsk,
)
from sds.identity_and_secrets.landlord_launch_write import WRITE_KEYS, WRITE_PATH, WriteAsk
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.landlord.answers import MALFORMED, Answer, couldnt_check
from sds.landlord.asks import Landlord
from sds.landlord.clients import NOBODYS, Client, ListError
from sds.landlord.created import listed_clients
from sds.landlord.journal import JournalError
from sds.landlord.launch_read import read_out
from sds.landlord.launch_start import start
from sds.landlord.launch_steps import run, write
from sds.landlord.launches import Launches, owned, remove_launch
from sds.landlord.vendors import VendorFailed
from sds.modules.github.branch_writer import Change, Removed, Written

LAUNCH_ONLY: Final = frozenset({LAUNCH_KEY})


def answer_launch_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s launch ask at `path`, one of `LAUNCH_ASKS`, with `body`."""
    keys, parse, act = LAUNCH_ASKS[path]
    given = object_from(body)
    if given is None or set(given) != keys:
        return Answer(MALFORMED)
    try:
        ask = parse(given)
    except ValueError:
        # Not swallowed: a value the contract refuses is the caller's mistake, a 400. The error's
        # text can repeat the value, so it isn't kept.
        return Answer(MALFORMED)
    try:
        clients = listed_clients(landlord.clients, landlord.launches.journal)
        return act(landlord.launches, client, clients.get(client, NOBODYS), ask)
    except (ListError, VendorFailed, JournalError) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no secret,
        # goes to the log line.
        launch = given.get(LAUNCH_KEY)
        return couldnt_check(launch if isinstance(launch, str) else None, str(error))


def _start_ask(given: dict[str, Any]) -> StartAsk:
    ask = StartAsk(**given)
    if not is_a_name(ask.repository):
        raise ValueError("a repository is the landlord's name for it")
    return ask


def _run_ask(given: dict[str, Any]) -> RunAsk:
    return RunAsk(_launch(given), given[STEP_KEY], given[COMMAND_KEY], given[TIME_LIMIT_KEY])


def _write_ask(given: dict[str, Any]) -> WriteAsk:
    entries = given[FILES_KEY]
    if type(entries) is not list:
        raise ValueError("a write's files are a list")
    return WriteAsk(_launch(given), given[STEP_KEY], tuple(_change(entry) for entry in entries))


def _close(launches: Launches, name: str, client: Client, launch: str) -> Answer:
    with launches.lock(launch):
        found = owned(launches, name, launch)
        if isinstance(found, Answer):
            return found
        for network in found.networks:
            launches.docker.disconnect(launch, network)
        launches.docker.remove_network(launch)
    return Answer(CLOSED_STATUS, {LAUNCH_KEY: launch}, launch)


def _remove(launches: Launches, name: str, client: Client, launch: str) -> Answer:
    with launches.lock(launch):
        found = owned(launches, name, launch)
        if isinstance(found, Answer):
            return found
        remove_launch(launches, found, "the instance asked")
    return Answer(REMOVE_STATUS, {LAUNCH_KEY: launch}, launch)


def _launch(given: dict[str, Any]) -> str:
    launch = given[LAUNCH_KEY]
    if not isinstance(launch, str) or not is_a_name(launch):
        raise ValueError("a launch is the landlord's name for it")
    return launch


def _change(entry: object) -> Change:
    """The round writer's change one entry of a write's files gives; `ValueError` otherwise."""
    if type(entry) is not dict:
        raise ValueError("an entry of a write's files is an object")
    if set(entry) == REMOVED_KEYS and entry[REMOVED_KEY] is True:
        return Removed(entry[PATH_KEY])
    content = entry.get(CONTENT_KEY)
    if set(entry) != HELD_KEYS or type(content) is not str:
        raise ValueError("an entry of a write's files is a file written or a path removed")
    if len(content) > -(-MOST_FILE_BYTES // 3) * 4:
        raise ValueError("a file written is at most the contract's bytes")
    try:
        decoded = base64.b64decode(content, validate=True)
    except binascii.Error:
        raise ValueError("a file's content is standard base64") from None
    return Written(entry[PATH_KEY], decoded, entry[MODE_KEY])


def _run(launches: Launches, name: str, client: Client, ask: RunAsk) -> Answer:
    return run(launches, name, ask)


def _write(launches: Launches, name: str, client: Client, ask: WriteAsk) -> Answer:
    return write(launches, name, ask)


type _Parse = Callable[[dict[str, Any]], Any]
type _Act = Callable[[Launches, str, Client, Any], Answer]
LAUNCH_ASKS: Final[dict[str, tuple[frozenset[str], _Parse, _Act]]] = {
    START_PATH: (START_KEYS, _start_ask, start),
    RUN_PATH: (RUN_KEYS, _run_ask, _run),
    WRITE_PATH: (WRITE_KEYS, _write_ask, _write),
    READ_PATH: (LAUNCH_ONLY, _launch, read_out),
    CLOSE_PATH: (LAUNCH_ONLY, _launch, _close),
    REMOVE_PATH: (LAUNCH_ONLY, _launch, _remove),
}
