"""A work's first entry through each door, and the flow with one in its record."""

import pytest

from sds.orchestrator.entries import Happened, Outcome, Requested
from sds.orchestrator.kind_of_work import DOOR, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import Stage

MEMBER = "member-1"
ANOTHER = "member-2"


def requested(flow, work=None, member=MEMBER):
    return Requested(
        work=work or flow.work,
        stage=Stage.INTAKE,
        round=1,
        by=flow.client,
        at=flow.start,
        text="Show prices on the menu.",
        client="client-1",
        member=member,
    )


def happened(flow, work=None, member=MEMBER):
    return Happened(
        work=work or flow.work,
        stage=Stage.INTAKE,
        round=1,
        by=flow.module_actor,
        at=flow.start,
        client="client-1",
        member=member,
        fact="dependency update 8",
        kind="test routine update",
    )


FIRST_ENTRIES = {Door.SOMEONE_ASKED: requested, Door.SOMETHING_HAPPENED: happened}


@pytest.fixture(params=list(FIRST_ENTRIES), ids=lambda door: door.name)
def door(request):
    return request.param


@pytest.fixture
def started(flow, door):
    """The flow, with the work's first entry through `door` in its record before anything else."""
    flow.record.add(FIRST_ENTRIES[door](flow))
    return flow


def intake_calls(flow, door, call):
    """Intake makes `call` once, and is done when there's a reply, with a line that says `door`.

    The call is at Intake, so a fact's work never reaches Propose, where the conveyor writes the
    version itself."""

    def script(given):
        if any(entry.key.name == call.name for entry in given.replies()):
            return Returned(Outcome.DONE, "it came in", facts=(DOOR.said(door),))
        return Returned(Outcome.CALL, "a module is called", call=call)

    flow.stages[Stage.INTAKE].script = script
