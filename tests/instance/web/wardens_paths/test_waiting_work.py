"""The Warden's retry and close of work waiting at Release, on the instance's web application: each
reads Release's time limit from the limits the factory was given (HQ decisions D-144 and D-145)."""

from datetime import timedelta

import pytest

from sds.orchestrator.entries import Closed, Moved, Retried
from sds.orchestrator.limits import TimeLimits
from sds.orchestrator.stages import Stage
from tests.instance.web.wardens_paths.conftest import CLOSES, RETRIES
from tests.orchestrator.stuck.conftest import add_refusal

# Shorter than the flow's own limit, so only the factory's limits make the work wait.
FACTORYS_LIMIT = timedelta(minutes=5)
CALL = "write-the-candidate"


@pytest.fixture
def waiting_work(flow, record):
    """The flow's work at Release, with a call there and its reply, copied to PostgreSQL in their
    order, and the flow's time past the factory's limit and within the flow's own."""
    flow.run_to(Stage.RELEASE)
    add_refusal(flow, CALL, flow.visits()[-1][1])
    for entry in flow.record.kept:
        record.add(entry)
    flow.now = flow.of(Moved)[-1].at + FACTORYS_LIMIT + timedelta(seconds=1)
    assert flow.orchestrator.past_limit(flow.work, flow.now) is None
    return flow


@pytest.fixture
def posted(application_with, headers, flow):
    """Post to a path of an application given the factory's limits: a retry names round 1."""
    limits = TimeLimits({stage: FACTORYS_LIMIT for stage in Stage})
    client = application_with(limits=limits)
    bodies = {CLOSES: {"work": flow.work}, RETRIES: {"work": flow.work, "round": 1}}
    return lambda path: client.post(path, json=bodies[path], headers=headers())


def entries_of(record, work, kind):
    return [entry for entry in record.entries(work) if type(entry) is kind]


def test_waiting_work_is_retried(posted, waiting_work, record):
    response = posted(RETRIES)
    assert (response.status_code, response.json()) == (200, {"taken": "stored"})
    [entry] = entries_of(record, waiting_work.work, Retried)
    assert (entry.stage, entry.call_name) == (Stage.RELEASE, CALL)


def test_waiting_work_is_closed(posted, waiting_work, record):
    response = posted(CLOSES)
    assert (response.status_code, response.json()) == (200, {"taken": "stored"})
    assert len(entries_of(record, waiting_work.work, Closed)) == 1
