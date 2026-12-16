"""The landlord's contract for creating a member's database, stated here once. What the three
creates share, the answer, the network, and the limits, is in `landlord_create_reply`.

- The ask: one `POST` to `CREATE_DATABASE_PATH` with the body `{"resource", "image", "network",
  "cpu_millicores", "memory_mib"}` and nothing else. The database is Postgres from `image`, pinned
  by its digest (rule 33; never a tag), on the client's apps network.
"""

from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.landlord_create_reply import (
    LIMITS_KEYS,
    check_limits,
    check_texts,
    limits_body,
)
from sds.identity_and_secrets.landlord_launch import IMAGE_KEY, is_a_pinned_image
from sds.identity_and_secrets.landlord_replies import RESOURCE

CREATE_DATABASE_PATH: Final = "/v1/create-database"
DATABASE_KEYS: Final = frozenset({RESOURCE, IMAGE_KEY, *LIMITS_KEYS})


@dataclass(frozen=True)
class DatabaseAsk:
    """What one ask to create a member's database names. Every value but a name is checked here
    and raises `ValueError`."""

    resource: str
    image: str
    network: str
    cpu_millicores: int
    memory_mib: int

    def __post_init__(self) -> None:
        check_texts(self.resource, self.network)
        if not is_a_pinned_image(self.image):
            raise ValueError("an image is a name pinned by its digest, as name@sha256:<64 hex>")
        check_limits(self.cpu_millicores, self.memory_mib)

    def names(self) -> tuple[str, ...]:
        return (self.resource, self.network)

    def body(self) -> dict[str, object]:
        return {
            RESOURCE: self.resource,
            IMAGE_KEY: self.image,
            **limits_body(self.network, self.cpu_millicores, self.memory_mib),
        }
