"""The landlord's heartbeats, whose alerts reach the Warden when the landlord can't send one itself:
one of its health, and one of whether it runs the approved release (`running_release`), each to an
address of its own.
`sds.identity_and_secrets.heartbeat` says what each beat sends and what its address is; this is that
heartbeat under the landlord's name, on the landlord's log. Each address is placed as the landlord's
other secrets are.
"""

from functools import partial
from typing import Final

from sds.identity_and_secrets import heartbeat
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.landlord.logs import log

HEADERS: Final = {"User-Agent": "sds-landlord/1"}


class Heartbeat(heartbeat.Heartbeat):
    """`fields` go in each of its log lines, to tell one heartbeat's from the other's."""

    def __init__(self, placed: PlacedFile, outbound: Outbound, **fields: object) -> None:
        super().__init__(placed, outbound, headers=HEADERS, log=partial(log, **fields))
