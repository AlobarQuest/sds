"""Intake's stage: its line says which door the work came in by (rule 4).

Work enters through one of Intake's two doors, and its first entry says which: a `Requested` is
the "someone asked" door's, and a `Happened` or a `SecretToRotate` the "something happened" door's.
The stage reads that entry, and its line is done, with the door as its fact; for a secret to rotate,
the line also names the secret, which the rotation's steps may act on (rule 25). It reads nothing
else and calls no station.

While SDS doesn't take change requests (`change_requests`), the conveyor writes Intake's line for a
client's request in place of running this stage, and the line refuses it.
"""

from typing import ClassVar, Final

from sds.orchestrator.entries import Happened, Outcome, Requested, SecretToRotate
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.place import first_entry, rotation_of
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage

DOORS: Final = {
    Requested: Door.SOMEONE_ASKED,
    Happened: Door.SOMETHING_HAPPENED,
    SecretToRotate: Door.SOMETHING_HAPPENED,
}


class IntakeStage:
    stage: ClassVar[Stage] = Stage.INTAKE

    def run(self, given: Given) -> Returned:
        """Done, saying the door. Work whose first entry isn't a door's raises `ValueError`."""
        first = first_entry(given.work, given.entries) or rotation_of(given.work, given.entries)
        if first is None:
            raise ValueError(f"{given.work}: the record holds no first entry from Intake's doors")
        door = DOORS[type(first)]
        names = (first.secret,) if isinstance(first, SecretToRotate) else ()
        return Returned(
            Outcome.DONE,
            f"it came in because {door.value}",
            names=names,
            facts=(DOOR.said(door),),
        )
