"""The client's cancel on the instance's web application: `POST /cancels` gives `cancel_my_work`
the work's name, the client's login token, and the instance's time (HQ decisions D-109 and D-114).
It's taken until Release starts, and refused after it. The read offers it only where it's taken."""

import json

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import FROM_MAKE, Cancelled, Outcome
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.stage_contract import Returned
from sds.orchestrator.stages import ORDER, Stage
from tests.decide.conftest import WHO_ANSWERED
from tests.instance.web.client_paths.conftest import CantCheck
from tests.orchestrator.lift.conftest import place_of
from tests.orchestrator.watch_and_report.conftest import deletes
from tests.record.reading.conftest import PORTFOLIO

STORED = (200, {"taken": "stored"})
CANT_CANCEL = (400, {"taken": "refused", "refusal": "CANT_CANCEL"})
NOT_A_CANCEL = (400, {"taken": "refused", "refusal": "NOT_A_REQUEST"})
BEFORE_RELEASE = ORDER[: ORDER.index(Stage.RELEASE)]


def answered(response):
    return response.status_code, response.json()


def offered(application_with, headers, flow):
    """What the client's read says they may do to the flow's work."""
    client = application_with(members=lambda: PORTFOLIO)
    response = client.get(f"/record/work?work={flow.work}", headers=headers())
    assert response.status_code == 200, response.json()
    return response.json()["work"]["place"]["may_do"]


@pytest.mark.parametrize("stage", BEFORE_RELEASE)
def test_the_client_cancels_their_work_at_each_stage_before_release_and_it_ends(
    cancel, watching, flow, stage, application_with, headers
):
    watching.run_to(stage)
    if stage is Stage.INTAKE:
        flow.step()  # Intake's line, which says someone asked for the work.
    assert place_of(flow).stage is stage
    assert offered(application_with, headers, flow) == ["cancel"]

    assert answered(cancel()) == STORED

    [entry] = flow.of(Cancelled)
    assert (entry.stage, entry.round, entry.by) == (stage, 1, WHO_ANSWERED)
    assert entry.by.kind is ActorKind.PERSON_AT_THE_CLIENT
    assert offered(application_with, headers, flow) == []
    ended = watching.run()
    assert ended.kind is (StepKind.FINISHED if stage in FROM_MAKE else StepKind.CANCELLED)
    assert place_of(flow).at_its_end
    # The member is left as it was: nothing was released, and from Make on its branch is deleted.
    released = [line for line in flow.lines() if line[0] is Stage.RELEASE]
    assert all(line[2] is Outcome.NOTHING_NEEDED for line in released)
    assert bool([call for call in watching.calls() if deletes(call)]) is (stage in FROM_MAKE)


def test_a_cancel_before_intakes_line_says_who_asked_couldnt_check(
    cancel, watching, flow, application_with, headers
):
    watching.run_to(Stage.INTAKE)
    assert offered(application_with, headers, flow) == []
    assert answered(cancel()) == (503, {"taken": "couldn't check"})
    assert flow.of(Cancelled) == []


@pytest.mark.parametrize("stage", [Stage.RELEASE, Stage.WATCH_AND_REPORT])
def test_a_cancel_once_release_has_started_is_refused(
    cancel, watching, flow, stage, application_with, headers
):
    watching.run_to(stage)
    assert offered(application_with, headers, flow) == []
    assert answered(cancel()) == CANT_CANCEL
    assert flow.of(Cancelled) == []


def says(flow, door, approval):
    """The flow's work came in by `door`, and `approval` approves it at Decide."""
    flow.stages[Stage.INTAKE].script = lambda given: Returned(
        Outcome.DONE, "taken in", facts=(DOOR.said(door),)
    )
    flow.stages[Stage.DECIDE].script = lambda given: Returned(
        Outcome.DONE, "approved", facts=(APPROVED_BY.said(approval),)
    )


@pytest.mark.parametrize("stage", [Stage.PROPOSE, Stage.DECIDE])
def test_work_that_happened_with_no_approval_yet_isnt_cancelled(
    cancel, watching, flow, stage, application_with, headers
):
    says(flow, Door.SOMETHING_HAPPENED, Approval.THE_CLIENT)
    watching.run_to(stage)
    assert offered(application_with, headers, flow) == []
    assert answered(cancel()) == CANT_CANCEL
    assert flow.of(Cancelled) == []


def test_a_cancel_sent_twice_adds_one_entry(cancel, watching, flow):
    watching.run_to(Stage.MAKE)
    assert answered(cancel()) == STORED
    kept = list(flow.record.kept)
    assert answered(cancel()) == CANT_CANCEL
    assert flow.record.kept == kept


def test_a_work_no_entry_names_is_refused_as_no_such_work(cancel, watching):
    watching.run_to(Stage.DECIDE)
    refused = (400, {"taken": "refused", "refusal": "NO_SUCH_WORK"})
    assert answered(cancel({"work": "work-not-there"})) == refused


def test_a_checker_that_couldnt_check_is_503_and_adds_nothing(
    application_with, headers, watching, flow
):
    watching.run_to(Stage.DECIDE)
    response = application_with(checker=CantCheck()).post(
        "/cancels", json={"work": flow.work}, headers=headers()
    )
    assert answered(response) == (503, {"taken": "couldn't check"})
    assert flow.of(Cancelled) == []


BODIES = {
    "not JSON": lambda work: b"not json at all",
    "a list": lambda work: json.dumps([work]).encode(),
    "a repeated name": lambda work: f'{{"work": "{work}", "work": "{work}"}}'.encode(),
    "another field": lambda work: json.dumps({"work": work, "reason": "made-up"}).encode(),
    "no work": lambda work: b"{}",
    "a number": lambda work: b'{"work": 7}',
}


@pytest.mark.parametrize("name", BODIES)
def test_a_body_that_isnt_one_cancel_is_refused(cancel, watching, flow, checker, token, name):
    watching.run_to(Stage.DECIDE)
    assert answered(cancel(content=BODIES[name](flow.work))) == NOT_A_CANCEL
    assert checker.asked == [token]
    assert flow.of(Cancelled) == []
