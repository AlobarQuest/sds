"""The landlord's contract for creating a member's database, stated here once. What the three
creates share, the answer, the network, and the limits, is in `landlord_create_reply`.

- The ask: one `POST` to `CREATE_DATABASE_PATH` with the body `{"resource", "network",
  "cpu_millicores", "memory_mib"}` and nothing else. The landlord creates it as Postgres from the
  image its own list pins by digest for the client (rule 33), never one an ask names, on the
  client's apps network.
"""

from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.landlord_create_reply import (
    LIMITS_KEYS,
    check_limits,
    check_texts,
    limits_body,
)
from sds.identity_and_secrets.landlord_replies import RESOURCE

CREATE_DATABASE_PATH: Final = "/v1/create-database"
DATABASE_KEYS: Final = frozenset({RESOURCE, *LIMITS_KEYS})


@dataclass(frozen=True)
class DatabaseAsk:
    """What one ask to create a member's database names. Every value but a name is checked here
    and raises `ValueError`."""

    resource: str
    network: str
    cpu_millicores: int
    memory_mib: int

    def __post_init__(self) -> None:
        check_texts(self.resource, self.network)
        check_limits(self.cpu_millicores, self.memory_mib)

    def names(self) -> tuple[str, ...]:
        return (self.resource, self.network)

    def body(self) -> dict[str, object]:
        return {
            RESOURCE: self.resource,
            **limits_body(self.network, self.cpu_millicores, self.memory_mib),
        }
