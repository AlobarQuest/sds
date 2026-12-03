"""The "add a request" path: the request starts its work at Intake, and approves nothing."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Moved, Requested, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY
from sds.orchestrator.stages import Stage
from sds.record.samples import CLIENT, INSTANCE, NOON
from tests.orchestrator.conftest import Flow


@pytest.fixture
def flow(request_named):
    flow = Flow()
    flow.work = request_named
    return flow


def test_the_conveyors_first_step_moves_the_stored_request_to_intake(
    portfolio, flow, checker, asked
):
    assert add_a_request(flow.record, checker, portfolio, asked()).taken is Taken.STORED
    assert [type(entry) for entry in flow.record.entries(flow.work)] == [Requested]
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits() == [(Stage.INTAKE, 1)]
    assert [type(entry) for entry in flow.record.entries(flow.work)] == [Requested, Moved]


def test_the_stored_request_approves_nothing(portfolio, flow, checker, asked):
    assert add_a_request(flow.record, checker, portfolio, asked()).taken is Taken.STORED
    flow.step()
    assert flow.of(StageLine) == []
    assert not any(
        name == APPROVED_BY.name
        for entry in flow.record.entries(flow.work)
        for name, _ in getattr(entry, "facts", ())
    )


def test_a_request_under_the_name_of_a_work_no_request_started_is_refused(
    portfolio, flow, checker, asked
):
    flow.step()
    kept = flow.record.entries(flow.work)
    answer = add_a_request(flow.record, checker, portfolio, asked())
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.ANOTHER_WORK
    assert flow.record.entries(flow.work) == kept


def test_a_request_sent_again_after_its_work_moved_adds_nothing(portfolio, flow, checker, asked):
    request = asked()
    assert add_a_request(flow.record, checker, portfolio, request).taken is Taken.STORED
    flow.step()
    kept = flow.record.entries(flow.work)
    assert add_a_request(flow.record, checker, portfolio, request).taken is Taken.STORED
    assert flow.record.entries(flow.work) == kept


def test_a_refused_or_unchecked_login_starts_no_work(
    portfolio, flow, checker, login_service, asked, keys_sender
):
    expired = asked(token=login_service.token(login_service.claims(exp=1)))
    assert add_a_request(flow.record, checker, portfolio, expired).taken is Taken.REFUSED
    keys_sender.reply = Reply(500, b"{}")
    assert add_a_request(flow.record, checker, portfolio, asked()).taken is Taken.COULDNT_CHECK
    assert flow.record.entries(flow.work) == ()


@pytest.mark.parametrize(
    "changes",
    [
        {"stage": Stage.PROPOSE},
        {"round": 2},
        {"by": INSTANCE},
        {"text": " "},
        {"text": None},
    ],
    ids=["another stage", "another round", "not a person at the client", "blank", "no text"],
)
def test_a_request_entry_is_at_intake_round_one_by_a_person_at_the_client(changes):
    whole = {"work": "request-1", "stage": Stage.INTAKE, "round": 1, "by": CLIENT, "at": NOON}
    with pytest.raises(ValueError):
        Requested(**{**whole, "text": "Add a page.", **changes})


def test_a_request_entrys_name_is_its_work():
    entry = Requested(work="request-1", stage=Stage.INTAKE, round=1, by=CLIENT, at=NOON, text="?")
    assert entry.key.name == entry.work == "request-1"
