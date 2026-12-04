"""Decide on the PostgreSQL record, end to end: the client's request, Propose's version, the
client's approval through the "add an answer" path, Decide's line, and the move to Make.

The record's PostgreSQL setup is `tests/record/conftest.py`'s, and the joined stages are
`tests/orchestrator/decide/conftest.py`'s, each taken as it is.
"""

import secrets
from datetime import timedelta

import pytest

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answered, Called, Moved, Outcome, Proposed, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from tests.orchestrator.decide.conftest import deciding
from tests.record.conftest import database, server

__all__ = ["database", "deciding", "server"]


@pytest.fixture
def flow(flow, database):
    """The flow's work, with a name no other test uses, in the PostgreSQL record."""
    flow.work = f"work-{secrets.token_hex(6)}"
    flow.record = database.record()
    return flow


def step_until(flow, kind):
    for minutes in range(20):
        flow.now = flow.start + timedelta(minutes=minutes)
        step = flow.step()
        if step.kind is kind:
            return step
    raise AssertionError(f"the work never gave {kind}")


def test_an_approval_on_postgresql_gives_decides_line_and_the_move_to_make(flow, deciding):
    step_until(flow, StepKind.WAITING)
    entries = flow.record.entries(flow.work)
    [stored] = [entry for entry in entries if type(entry) is Proposed]
    assert [entry.stage for entry in entries if type(entry) is Called] == [
        Stage.PROPOSE,
        Stage.DECIDE,
    ]

    assert deciding.answer() == STORED
    step_until(flow, StepKind.MOVED)

    entries = flow.record.entries(flow.work)
    [answered] = [entry for entry in entries if type(entry) is Answered]
    [line] = [e for e in entries if type(e) is StageLine and e.stage is Stage.DECIDE]
    [to_make] = [e for e in entries if type(e) is Moved and e.stage is Stage.MAKE]
    assert answered.fingerprint == fingerprint(stored.version)
    assert (line.outcome, APPROVED_BY.read(line.facts)) == (Outcome.DONE, Approval.THE_CLIENT)
    assert entries.index(answered) < entries.index(line) < entries.index(to_make)
