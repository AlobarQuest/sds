"""The landlord's contract for creating the client's Change Manager, stated here once. What the
three creates share, the answer, the network, and the limits, is in `landlord_create_reply`.

- The ask: one `POST` to `CREATE_CHANGE_MANAGER_PATH` with the body `{"resource", "network",
  "port", "cpu_millicores", "memory_mib", "domains"}` and nothing else. The landlord creates it
  from the Change Manager image its own list pins by digest for the client (rule 33), never one an
  ask names, on the client's instance network, serving on `port`, from 1 to 65535, at its public
  `domains`, each one of its client's instance network's hosts.
"""

from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.landlord_create_reply import (
    DOMAINS_KEY,
    LIMITS_KEYS,
    PORT_KEY,
    check_limits,
    check_port,
    check_texts,
    checked_domains,
    limits_body,
)
from sds.identity_and_secrets.landlord_replies import RESOURCE

CREATE_CHANGE_MANAGER_PATH: Final = "/v1/create-change-manager"
CHANGE_MANAGER_KEYS: Final = frozenset({RESOURCE, PORT_KEY, DOMAINS_KEY, *LIMITS_KEYS})


@dataclass(frozen=True)
class ChangeManagerAsk:
    """What one ask to create the client's Change Manager names. Every value but a name is
    checked here and raises `ValueError`."""

    resource: str
    network: str
    port: int
    cpu_millicores: int
    memory_mib: int
    domains: tuple[str, ...]

    def __post_init__(self) -> None:
        check_texts(self.resource, self.network)
        check_port(self.port)
        check_limits(self.cpu_millicores, self.memory_mib)
        # The body gives a list; the ask holds a tuple, so two asks alike compare equal.
        object.__setattr__(self, "domains", checked_domains(self.domains))

    def names(self) -> tuple[str, ...]:
        return (self.resource, self.network)

    def body(self) -> dict[str, object]:
        return {
            RESOURCE: self.resource,
            PORT_KEY: self.port,
            DOMAINS_KEY: list(self.domains),
            **limits_body(self.network, self.cpu_millicores, self.memory_mib),
        }
