"""An exposed credential SDS can't rotate: the notice it starts, in the record of work, outside the
flow (the model's "Secrets": "An exposed credential SDS can't rotate"; rules 24 and 28).

A notice is a work's name and its entries, and never moves through the stages: SDS stops nothing,
since only the client rotating the credential at its vendor ends the harm. Its name starts with
`EXPOSURE_WORK`, so the runner never steps it and no stage reads it. Its entries:

- `Exposed`, its first: the reported fact, by the module that reported it. It names the client, the
  secret by the store's name, the fact's own name, and the member the fact is about, or none.
- `ToldOfExposure`, by the instance, each time it's raised: number 1 at once, and each after it the
  notice's interval later. Change Manager shows the client each one from the record, and it says
  whether the Warden was told too, as the setting gave it then.
- `MarkedRotated`, by the person at the client who marked the credential rotated, on Change
  Manager's "add an answer" path. SDS doesn't check the new value: its vendor holds it. A notice
  has one mark, and none is raised after it.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Entry
from sds.orchestrator.stages import Stage

EXPOSURE_WORK: Final = "exposed credential: "


def exposure_work(client: str, fact: str) -> str:
    """The name of the notice an exposed fact starts."""
    return EXPOSURE_WORK + json.dumps([client, fact], ensure_ascii=False)


def is_an_exposure(work: object) -> bool:
    return type(work) is str and work.startswith(EXPOSURE_WORK)


def _at_its_start(entry: Entry, what: str) -> None:
    if (entry.stage, entry.round) != (Stage.INTAKE, 1):
        raise ValueError(f"{what} is part of a notice, which stays at Intake, round 1")


@dataclass(frozen=True, kw_only=True)
class Exposed(Entry):
    """A credential SDS can't rotate, reported exposed: the first entry of its notice. Its name is
    its work's, and it approves nothing."""

    # The Warden's is read one release before it's written.
    by_whom = frozenset({ActorKind.MODULE, ActorKind.WARDEN})

    client: str
    secret: str
    fact: str
    member: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        _at_its_start(self, "an exposed credential")
        for what, name in (("a client", self.client), ("its secret", self.secret)):
            if type(name) is not str or not name.strip():
                raise ValueError(f"an exposed credential names {what}")
        if type(self.fact) is not str or not self.fact.strip():
            raise ValueError("an exposed credential names its fact")
        if self.member is not None and (type(self.member) is not str or not self.member.strip()):
            raise ValueError("an exposed credential names a member, or none")

    @property
    def name(self) -> str:
        return self.work


@dataclass(frozen=True, kw_only=True)
class ToldOfExposure(Entry):
    """The client was told of the exposure, the `number`th time, and the Warden too when `warden`.
    Its name is its number, so a pass run again adds nothing."""

    by_whom = frozenset({ActorKind.INSTANCE})

    number: int
    warden: bool

    def __post_init__(self) -> None:
        super().__post_init__()
        _at_its_start(self, "a telling")
        if type(self.number) is not int or self.number < 1:
            raise ValueError("a telling is numbered from 1")
        if type(self.warden) is not bool:
            raise ValueError("a telling says whether the Warden was told")

    @property
    def name(self) -> str:
        return str(self.number)


@dataclass(frozen=True, kw_only=True)
class MarkedRotated(Entry):
    """The client marked the exposed credential rotated (rule 31: by the person the login names)."""

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    def __post_init__(self) -> None:
        super().__post_init__()
        _at_its_start(self, "a mark")


@dataclass(frozen=True)
class Exposure:
    """A notice, read from its entries: its fact, each telling in order, and its mark or None."""

    exposed: Exposed
    told: tuple[ToldOfExposure, ...]
    marked: MarkedRotated | None


def exposure_of(work: str, entries: Sequence[Entry]) -> Exposure | None:
    """The notice, when exactly one of `entries` is its own `Exposed`; None otherwise."""
    if not is_an_exposure(work):
        return None
    exposed = [entry for entry in entries if type(entry) is Exposed and entry.work == work]
    if len(exposed) != 1:
        return None
    told = sorted(
        (entry for entry in entries if type(entry) is ToldOfExposure and entry.work == work),
        key=lambda entry: entry.number,
    )
    marks = [entry for entry in entries if type(entry) is MarkedRotated and entry.work == work]
    return Exposure(exposed[0], tuple(told), marks[0] if marks else None)
