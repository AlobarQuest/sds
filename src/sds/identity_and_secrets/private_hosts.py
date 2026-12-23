"""The two hosts SDS calls over plain HTTP, since neither has a public address (D-155): a client's
instance, which its Change Manager calls on the client's instance network, and the landlord, which
instances call on the landlord's own network.

The code names the two and fixes the port each listens on. A setting gives only the container's
name of the one its process calls, so no setting adds a third or picks a port (rule 32). A name is
one lowercase label that starts with a letter: with no dot it's never a public DNS name, and it's
never an address, not even one written as a number. The sender connects only to a host on
its process's own networks (`https_sender`).

A private network doesn't stand in for a credential: each still checks its caller's at every
request.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Final, TypeGuard

PRIVATE_NAME: Final = re.compile(r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")


class Private(Enum):
    """Which private host. Its value is the port it listens on."""

    INSTANCE = 8000
    LANDLORD = 8080

    @property
    def port(self) -> int:
        return self.value


def is_a_private_name(name: object) -> TypeGuard[str]:
    return isinstance(name, str) and PRIVATE_NAME.fullmatch(name) is not None


@dataclass(frozen=True)
class PrivateHost:
    """One private host, by its container's name."""

    which: Private
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.which, Private):
            raise ValueError("a private host is the instance or the landlord")
        if not is_a_private_name(self.name):
            raise ValueError("a private host's name is a container's: one label, with no port")

    @property
    def origin(self) -> str:
        return f"http://{self.name}:{self.which.port}"
