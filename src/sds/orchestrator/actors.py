"""Who acted. Nothing else is accepted."""

from dataclasses import dataclass
from enum import Enum


class ActorKind(Enum):
    PERSON_AT_THE_CLIENT = "a person at the client"
    WARDEN = "the Warden"
    INSTANCE = "an instance"
    MODULE = "a module"
    MODEL = "a model"


PEOPLE = frozenset({ActorKind.PERSON_AT_THE_CLIENT, ActorKind.WARDEN})


@dataclass(frozen=True)
class Actor:
    kind: ActorKind
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ActorKind):
            raise ValueError(f"not a kind of actor: {self.kind!r}")
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("an actor has a name")
