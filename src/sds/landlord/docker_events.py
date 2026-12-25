"""Docker's own word that a container started, as it happens: its Engine API's events, over its
socket, for `hold_moves`."""

import http.client
import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import IO, Final
from urllib.parse import urlencode

from sds.checks.json_object import object_from
from sds.landlord.docker import API
from sds.landlord.unix_http import UnixConnection
from sds.landlord.vendors import VendorFailed

FILTERS: Final = {"type": ["container"], "event": ["start"]}
# How long past its end the stream may take to close.
CLOSES_WITHIN: Final = 10.0
# The most one event may hold: its container's labels are in it.
EVENT_CAP: Final = 1024 * 1024


@contextmanager
def started_containers(socket_path: str, seconds: float) -> Iterator[Iterator[str]]:
    """The id of each container that starts from just before this is entered until `seconds` later,
    when Docker closes the stream. What starts before the first id is asked for is given too, so a
    caller that looks at every container inside it misses none. `VendorFailed` when Docker fails, or
    gives what isn't an event."""
    now = time.time()
    query = urlencode(
        # Docker gives the events since then too, so none falls between the answer and its stream.
        {"since": int(now), "until": int(now + seconds), "filters": json.dumps(FILTERS)}
    )
    longest = seconds + CLOSES_WITHIN
    deadline = time.monotonic() + longest
    connection = UnixConnection(socket_path, longest)
    try:
        try:
            connection.request("GET", f"{API}/events?{query}")
            reply = connection.getresponse()
        except (OSError, http.client.HTTPException) as error:
            raise VendorFailed(f"Docker gave no events: {type(error).__name__}") from None
        if reply.status != 200:
            raise VendorFailed(f"Docker answered {reply.status} to GET /events")
        yield _ids(reply, deadline)
    finally:
        connection.close()


def _ids(reply: IO[bytes], deadline: float) -> Iterator[str]:
    while True:
        if time.monotonic() > deadline:
            raise VendorFailed("Docker's events ran past their end")
        try:
            line = reply.readline(EVENT_CAP)
        except (OSError, http.client.HTTPException) as error:
            raise VendorFailed(f"Docker's events stopped: {type(error).__name__}") from None
        if not line:
            return
        if line.strip():
            yield _started(line)


def _started(line: bytes) -> str:
    actor = (object_from(line) or {}).get("Actor")
    found = actor.get("ID") if isinstance(actor, dict) else None
    if not isinstance(found, str) or not found.isalnum():
        raise VendorFailed("one of Docker's events names no container")
    return found
