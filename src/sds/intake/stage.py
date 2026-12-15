"""Intake's stage: its line says which door the work came in by (rule 4).

Work enters through one of Intake's two doors, and its first entry says which: a `Requested` is
the "someone asked" door's, and a `Happened` the "something happened" door's. The stage reads that
entry, and its line is done, with the door as its fact. It reads nothing else and calls no station.
"""

from typing import ClassVar, Final

from sds.orchestrator.entries import Happened, Outcome, Requested
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.place import first_entry
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage

DOORS: Final = {Requested: Door.SOMEONE_ASKED, Happened: Door.SOMETHING_HAPPENED}


class IntakeStage:
    stage: ClassVar[Stage] = Stage.INTAKE

    def run(self, given: Given) -> Returned:
        """Done, saying the door. Work whose first entry isn't a door's raises `ValueError`."""
        first = first_entry(given.work, given.entries)
        if first is None:
            raise ValueError(f"{given.work}: the record holds no first entry from Intake's doors")
        door = DOORS[type(first)]
        return Returned(Outcome.DONE, f"it came in because {door.value}", facts=(DOOR.said(door),))
