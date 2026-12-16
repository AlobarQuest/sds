"""The landlord's contract for creating the client's Change Manager, stated here once. What the
three creates share, the answer, the network, and the limits, is in `landlord_create_reply`.

- The ask: one `POST` to `CREATE_CHANGE_MANAGER_PATH` with the body `{"resource", "network",
  "port", "cpu_millicores", "memory_mib"}` and nothing else. The landlord creates it from the
  Change Manager image its own list pins by digest for the client (rule 33), never one an ask
  names, on the client's instance network, serving on `port`, from 1 to 65535.
"""

from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.landlord_create_reply import (
    LIMITS_KEYS,
    PORT_KEY,
    check_limits,
    check_port,
    check_texts,
    limits_body,
)
from sds.identity_and_secrets.landlord_replies import RESOURCE

CREATE_CHANGE_MANAGER_PATH: Final = "/v1/create-change-manager"
CHANGE_MANAGER_KEYS: Final = frozenset({RESOURCE, PORT_KEY, *LIMITS_KEYS})


@dataclass(frozen=True)
class ChangeManagerAsk:
    """What one ask to create the client's Change Manager names. Every value but a name is
    checked here and raises `ValueError`."""

    resource: str
    network: str
    port: int
    cpu_millicores: int
    memory_mib: int

    def __post_init__(self) -> None:
        check_texts(self.resource, self.network)
        check_port(self.port)
        check_limits(self.cpu_millicores, self.memory_mib)

    def names(self) -> tuple[str, ...]:
        return (self.resource, self.network)

    def body(self) -> dict[str, object]:
        return {
            RESOURCE: self.resource,
            PORT_KEY: self.port,
            **limits_body(self.network, self.cpu_millicores, self.memory_mib),
        }
