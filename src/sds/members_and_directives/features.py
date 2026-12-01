"""Services and features. Code declares each feature, in a `Declared` list."""

from dataclasses import dataclass
from enum import Enum

from sds.members_and_directives.declared import require_a_name


class Service(Enum):
    RUN = "Run"
    UPDATE = "Update"
    CHANGE = "Change"


@dataclass(frozen=True)
class Feature:
    """One thing SDS offers a client. It belongs to one service and is mandatory or optional."""

    name: str
    service: Service
    mandatory: bool

    def __post_init__(self) -> None:
        require_a_name("a feature", self.name)
        if not isinstance(self.service, Service):
            raise ValueError(f"feature {self.name!r} needs a service")
        if not isinstance(self.mandatory, bool):
            raise ValueError(f"feature {self.name!r} is mandatory or not")
