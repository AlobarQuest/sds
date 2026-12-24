"""A client whose change request SDS refused reads why on the work's page, as the real instance
gives it."""

import html
from typing import cast

from sds.change_manager.pages import work_page
from sds.intake.change_requests import CHANGE_REQUESTS, REFUSED_AT_INTAKE
from sds.intake.stage import IntakeStage
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stage_contract import StageContract
from sds.orchestrator.stages import Stage
from tests.change_manager.conftest import read_work
from tests.decide.conftest import requested
from tests.orchestrator.conftest import Flow


def test_the_works_page_shows_the_client_why_sds_refused_the_request(record, real_caller, token):
    flow = Flow()
    flow.change_requests = CHANGE_REQUESTS
    flow.joined[Stage.INTAKE] = cast(StageContract, IntakeStage())
    flow.record = record
    record.add(requested(flow))
    assert flow.run().kind is StepKind.FINISHED
    work = read_work(real_caller, token, flow.work).given
    assert REFUSED_AT_INTAKE in html.unescape(bytes(work_page(work).body).decode())
