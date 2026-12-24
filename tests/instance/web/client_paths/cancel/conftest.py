"""A client's cancel through the instance: work taken to a stage on an in-memory record, with
Watch and report's own stage joined, so it can end; and a way to post a cancel of it."""

import pytest

from tests.orchestrator.watch_and_report.conftest import Watching


@pytest.fixture
def watching():
    return Watching()


@pytest.fixture
def flow(watching):
    return watching.flow


@pytest.fixture
def record(flow):
    return flow.record


@pytest.fixture
def cancel(post, flow):
    """Post a cancel of the flow's work, or of the body given, with the headers given."""

    def posted(body=None, **sent):
        return post("/cancels", {"work": flow.work} if body is None else body, **sent)

    return posted
