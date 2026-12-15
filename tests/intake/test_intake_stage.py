"""Intake's stage: its line says the door the work came in by, and nothing else."""

import pytest

from sds.intake.stage import IntakeStage
from sds.orchestrator.entries import Happened, Moved, Outcome, Requested
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.stage_contract import Given, contract_problems
from sds.orchestrator.stages import Stage
from sds.record.samples import CLIENT, INSTANCE, MODULE, NOON

WORK = "work-a"


def given(first):
    moved = Moved(work=WORK, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON)
    return Given(work=WORK, stage=Stage.INTAKE, round=1, entries=(first, moved))


HAPPENED = Happened(
    work=WORK,
    stage=Stage.INTAKE,
    round=1,
    by=MODULE,
    at=NOON,
    client="client-a",
    member="member-a",
    fact="a fact",
    kind="a kind",
)
REQUESTED = Requested(
    work=WORK,
    stage=Stage.INTAKE,
    round=1,
    by=CLIENT,
    at=NOON,
    text="Add a page.",
    client="client-a",
    member="member-a",
)


@pytest.mark.parametrize(
    ("first", "door"),
    [(HAPPENED, Door.SOMETHING_HAPPENED), (REQUESTED, Door.SOMEONE_ASKED)],
)
def test_the_line_says_the_door(first, door):
    returned = IntakeStage().run(given(first))
    assert returned.outcome is Outcome.DONE
    assert DOOR.read(returned.facts) is door
    assert contract_problems(given(first), returned) == ()


def test_work_with_no_first_entry_of_a_door_raises():
    moved = Moved(work=WORK, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON)
    with pytest.raises(ValueError):
        IntakeStage().run(Given(work=WORK, stage=Stage.INTAKE, round=1, entries=(moved,)))
