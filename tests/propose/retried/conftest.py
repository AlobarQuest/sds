"""A request at Propose whose drafts all failed, in memory and on PostgreSQL."""

from datetime import timedelta
from typing import Any

import pytest

from sds.orchestrator.entries import DraftTried, Requested
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from sds.orchestrator.stages import Stage
from sds.propose.draft_station import DraftStation
from sds.propose.draft_tries import MOST_TRIES
from sds.propose.stage import ProposeStage
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.conftest import START, Flow, InMemoryRecord
from tests.propose.draft.conftest import CLIENT, LIMIT, MEMBER
from tests.propose.station.conftest import MODEL, Others
from tests.record.conftest import new_database, server

__all__ = ["checker", "new_database", "server", "token"]


def numbers(record, work):
    return [entry.number for entry in record.entries(work) if type(entry) is DraftTried]


def failed_request(record, model, tries=MOST_TRIES):
    """A request at Propose whose drafts all failed, on `record`. `tries` is the setting."""
    flow: Any = Flow()
    flow.record = record
    flow.size_limit = LIMIT
    flow.draft_tries = tries
    flow.joined[Stage.PROPOSE] = ProposeStage()
    flow.model = DraftStation(
        MODEL,
        model,
        record,
        size_limit=LIMIT,
        tries=tries,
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
    assert numbers(record, flow.work) == list(range(1, tries + 1))
    return flow


def goes_past_its_limit(flow):
    """Move the time past the limit of where the work stands now."""
    place = place_of(flow)
    assert place.limit_counts_from is not None
    flow.now = place.limit_counts_from + flow.limits.of(place.stage) + timedelta(seconds=1)


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


@pytest.fixture
def retry(checker, token):
    """Send the Warden's retry of a flow's work, in round 1, by the flow's time."""

    def sent(flow, record=None, by=checker):
        arrived = RetryArrival(work=flow.work, token=token, at=flow.now, round=1)
        return retry_the_work(
            record or flow.record, by, arrived, limits=flow.limits, draft_tries=flow.draft_tries
        )

    return sent


@pytest.fixture(params=["in memory", "PostgreSQL"])
def record(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("new_database")().in_service().record()
