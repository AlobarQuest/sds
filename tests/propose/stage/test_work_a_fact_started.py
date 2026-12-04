"""Propose's stage, given work a reported fact started: the conveyor writes its proposal version
before the stage runs, so the stage is done; run with none there, it raises by name, and asks no
model."""

from datetime import UTC, datetime

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Happened, Outcome, Proposed
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import ProposalVersion
from sds.propose.stage import NotWrittenByTheConveyorError, OtherWorkNotSettledError, ProposeStage
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch

AT = datetime(2026, 1, 1, tzinfo=UTC)
WORK = "work-1"
MODULE = Actor(ActorKind.MODULE, "module-1")
CHANGE = "test routine update"


def happened():
    return Happened(
        work=WORK,
        stage=Stage.INTAKE,
        round=1,
        by=MODULE,
        at=AT,
        client="client-1",
        member="member-1",
        fact="library release 1",
        kind=CHANGE,
    )


def proposed():
    version = ProposalVersion(
        restatement="Update a library.",
        what_would_change="Its pin moves.",
        may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, "pyproject.toml"),)),
        client="client-1",
        member="member-1",
        what_the_client_sees="The library at its new version.",
        kind=CHANGE,
    )
    return Proposed(
        work=WORK, stage=Stage.PROPOSE, round=1, by=MODULE, at=AT, number=1, version=version
    )


def given(*entries):
    return Given(WORK, Stage.PROPOSE, 1, tuple(entries))


def test_with_its_version_stored_it_is_done():
    returned = ProposeStage().run(given(happened(), proposed()))
    assert returned.outcome is Outcome.DONE
    assert returned.line == "proposal version 1 is in the record"
    assert returned.call is None


def test_with_no_version_it_raises_that_the_conveyor_writes_it_and_asks_no_model():
    with pytest.raises(NotWrittenByTheConveyorError, match="the conveyor writes") as raised:
        ProposeStage().run(given(happened()))
    assert "never a model" in str(raised.value)


def test_it_is_not_the_error_for_work_with_neither_first_entry():
    assert not issubclass(NotWrittenByTheConveyorError, OtherWorkNotSettledError)
    with pytest.raises(OtherWorkNotSettledError):
        ProposeStage().run(given())
