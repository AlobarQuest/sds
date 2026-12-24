"""The Warden's retry of stuck work, as it arrives: a login checker that knows one token and names
the Warden for it, and a way to send a retry.

The stuck work is `tests/orchestrator/stuck/conftest.py`'s, and the checker and the record's
stand-ins are `tests/orchestrator/close/conftest.py`'s, each taken as it is.
"""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Retried
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.retry_the_work import RetryArrival, retry_the_work
from tests.orchestrator.close.conftest import checker, token
from tests.orchestrator.stuck.conftest import stuck

__all__ = ["checker", "stuck", "token"]


@pytest.fixture
def arrival(flow, token):
    """A retry of the flow's work, with a token the checker accepts, and any field changed."""
    arrived = RetryArrival(work=flow.work, token=token, at=flow.now, round=1)
    return lambda **changes: replace(arrived, **changes)


@pytest.fixture
def retry(flow, checker, arrival):
    """Send a retry to the flow's record: the one that `arrival` makes, or the one given."""
    return lambda arrived=None, record=None, by=None: retry_the_work(
        record or flow.record,
        by or checker,
        arrived or arrival(),
        limits=flow.limits,
        draft_tries=flow.draft_tries,
    )


def place_of(flow):
    place = where_it_stands(flow.work, flow.record.entries(flow.work))
    assert place is not None
    return place


def retries_of(flow):
    return flow.of(Retried)
