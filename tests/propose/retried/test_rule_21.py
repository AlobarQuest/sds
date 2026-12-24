"""The Warden's retry of a request at Propose, as SDS reads it (rule 21): a request whose drafts all
failed gets its tries and its time limit again, and its tries' numbers go on rising. SDS writes no
such retry yet, so each here is put in the record by hand."""

from datetime import timedelta
from typing import Any

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import DraftTried, Moved, Replied, Requested, Retried, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.propose.draft_station import DraftStation
from sds.propose.draft_tries import MOST_TRIES
from sds.propose.stage import DRAFT_CALL, ProposeStage
from tests.orchestrator.conftest import START, Flow, InMemoryRecord
from tests.propose.draft.conftest import CLIENT, LIMIT, MEMBER, reply
from tests.propose.station.conftest import (
    MODEL,
    WORDS,
    Others,
    ScriptedModel,
    asked,
    one_request,
    replied,
    station,
)
from tests.record.conftest import new_database, server

__all__ = ["new_database", "server"]

LATER = START + timedelta(hours=5)


def retry(work, name, at=LATER, round=1):
    return Retried(
        work=work, stage=Stage.PROPOSE, round=round, by=Flow.warden, at=at, call_name=name
    )


def numbers(record, work):
    return [entry.number for entry in record.entries(work) if type(entry) is DraftTried]


def test_rule_21_a_retry_gives_the_draft_its_tries_again_and_the_numbers_go_on():
    record = one_request()
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES * 3)))
    drafting = station(model, record=record)
    work = asked().work
    for given in (1, 2, 3):
        for _ in range(MOST_TRIES + 2):
            assert drafting.call(asked()) is None
        assert numbers(record, work) == list(range(1, MOST_TRIES * given + 1))
        record.add(retry(work, str(MOST_TRIES * given)))


def test_rule_21_a_retry_of_another_round_gives_no_tries():
    record = one_request()
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES + 1)))
    drafting = station(model, record=record)
    work = asked().work
    for _ in range(MOST_TRIES):
        drafting.call(asked())
    drafting.call(asked(round=2))
    record.add(retry(work, "1", round=2))
    assert drafting.call(asked()) is None
    assert len(model.sent) == MOST_TRIES + 1


def failed_request(record, model):
    """A request at Propose whose drafts all failed, on `record`."""
    flow: Any = Flow()
    flow.record = record
    flow.size_limit = LIMIT
    flow.joined[Stage.PROPOSE] = ProposeStage()
    flow.model = DraftStation(
        MODEL,
        model,
        record,
        size_limit=LIMIT,
        tries=MOST_TRIES,
        clock=lambda: flow.now,
        others=Others(),
    )
    record.add(
        Requested(
            work=flow.work,
            stage=Stage.INTAKE,
            round=1,
            by=flow.client,
            at=START,
            text="Add a page that lists the open invoices.",
            client=CLIENT,
            member=MEMBER,
        )
    )
    for _ in range(MOST_TRIES + 10):
        flow.step()
    assert numbers(record, flow.work) == list(range(1, MOST_TRIES + 1))
    return flow


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


@pytest.fixture(params=["in memory", "PostgreSQL"])
def record(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("new_database")().in_service().record()


def test_rule_21_the_retried_request_has_its_time_limit_again_and_goes_on(record):
    model = ScriptedModel(*(replied(WORDS) for _ in range(MOST_TRIES)), replied(reply()))
    flow = failed_request(record, model)
    flow.now = LATER
    late = flow.limits.past(place_of(flow), flow.now)
    assert late is not None

    record.add(retry(flow.work, str(MOST_TRIES)))

    [kept] = [entry for entry in record.entries(flow.work) if type(entry) is Retried]
    assert (kept.stage, kept.name) == (Stage.PROPOSE, str(MOST_TRIES))
    place = place_of(flow)
    assert (place.stage, place.limit_counts_from) == (Stage.PROPOSE, LATER)
    assert flow.limits.past(place, flow.now) is None

    assert flow.step().kind is StepKind.REPLIED
    assert numbers(record, flow.work) == list(range(1, MOST_TRIES + 2))
    entries = record.entries(flow.work)
    assert [entry.name for entry in entries if type(entry) is Replied] == [DRAFT_CALL]
    for _ in range(10):
        if place_of(flow).stage is not Stage.PROPOSE:
            break
        flow.step()
    entries = record.entries(flow.work)
    assert not [entry for entry in entries if type(entry) is Stopped]
    assert [entry.stage for entry in entries if type(entry) is Moved][-1] is Stage.DECIDE
