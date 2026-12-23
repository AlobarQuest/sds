"""Whether Docker replies now: its Engine API's own ping, over the socket the landlord uses."""

import http.client
from pathlib import Path
from typing import Final

from sds.landlord.unix_http import UnixConnection
from sds.landlord.vendors import VendorFailed

PING: Final = "/_ping"
PING_TIMEOUT: Final = 10.0
PONG: Final = b"OK"


def ping(socket: Path) -> None:
    """Returns when Docker answers its ping as it should, and raises `VendorFailed` when not."""
    connection = UnixConnection(str(socket), PING_TIMEOUT)
    try:
        connection.request("GET", PING)
        reply = connection.getresponse()
        body = reply.read(len(PONG) + 1)
    except (OSError, http.client.HTTPException) as error:
        raise VendorFailed(f"Docker gave no answer: {type(error).__name__}") from None
    finally:
        connection.close()
    if reply.status != 200 or body != PONG:
        raise VendorFailed(f"Docker answered {reply.status} to its ping, not its OK")
