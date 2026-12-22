"""A client's request in the conveyor as this release of SDS runs it: change requests are refused.
The model station fails the test if it's called."""

from typing import cast

import pytest

from sds.intake.change_requests import CHANGE_REQUESTS
from sds.intake.stage import IntakeStage
from sds.orchestrator.entries import Requested
from sds.orchestrator.stage_contract import StageContract
from sds.orchestrator.stages import Stage
from sds.propose.stage import ProposeStage
from tests.orchestrator.conftest import Flow

ASKED = "Add a page that lists the open invoices."


def never_called(asked):
    raise AssertionError("a model was called")


class RequestFlow(Flow):
    """A flow whose work a person at the client asked for, with Intake's, Propose's, and Watch and
    report's own stages."""

    def __init__(self):
        super().__init__()
        self.joined[Stage.INTAKE] = cast(StageContract, IntakeStage())
        self.joined[Stage.PROPOSE] = cast(StageContract, ProposeStage())
        self.join_watch_and_report()
        self.model.script = never_called
        self.change_requests = CHANGE_REQUESTS
        self.record.add(
            Requested(
                work=self.work,
                stage=Stage.INTAKE,
                round=1,
                by=self.client,
                at=self.now,
                text=ASKED,
                client="client-1",
                member="member-1",
            )
        )


@pytest.fixture
def asked():
    """The request as Intake's door stored it: it hasn't entered the flow."""
    return RequestFlow()
