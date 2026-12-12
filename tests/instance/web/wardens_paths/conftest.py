"""The Warden's path under test: a request that came to the Warden on the PostgreSQL record, a
Warden's login checker that knows one token, Change Manager's credential, and a way to post a close.
Stuck work, made the same way, and a way to post a retry.

The request is taken to the Warden in memory with `tests/orchestrator/close/conftest.py`'s helper,
then copied to the record's PostgreSQL database, as the client's paths' `at_decide` is. The record,
the credential, the token, the headers, and the watched application are the client's paths'
fixtures, taken as they are. The client's login checker is the one that refuses every token, so
nothing here closes through it. Every secret here is made when the tests run, and no file holds one.
Held work, rolled back and held at Watch and report in memory as `tests/orchestrator/lift/`'s is,
then copied to the record under the flow's work's name, and a way to post a lift.
"""

from dataclasses import replace

import pytest

from tests.instance.web.client_paths.conftest import (
    answer_body,
    application_with,
    at_decide,
    client,
    clock,
    credential,
    flow,
    headers,
    members,
    old_credential_text,
    portfolio,
    post,
    record,
    request_body,
    token,
    watched,
)
from tests.orchestrator.close.conftest import KnowsOneToken, came_to_the_warden
from tests.orchestrator.lift.conftest import held
from tests.orchestrator.stuck.conftest import stuck

__all__ = [
    "answer_body",
    "application_with",
    "at_decide",
    "client",
    "clock",
    "credential",
    "flow",
    "headers",
    "held",
    "members",
    "old_credential_text",
    "portfolio",
    "post",
    "record",
    "request_body",
    "stuck",
    "token",
    "watched",
]
CLOSES = "/closes"
RETRIES = "/retries"
LIFTS = "/lifts"


class NamesTheWarden(KnowsOneToken):
    """Names the Warden for its one token, and keeps each token it's asked about."""

    def __init__(self, token):
        super().__init__(token)
        self.asked = []

    def check(self, token):
        self.asked.append(token)
        return super().check(token)


@pytest.fixture
def wardens_checker(token):
    return NamesTheWarden(token)


@pytest.fixture
def came(flow, record):
    """The flow's work, taken to the Warden in memory, with its entries copied to PostgreSQL in
    their order."""
    came_to_the_warden(flow)
    for entry in flow.record.kept:
        record.add(entry)
    return flow


@pytest.fixture
def close(post, flow):
    """Post a close of the flow's work, or of the body given, with the headers given."""

    def posted(body=None, **sent):
        return post(CLOSES, {"work": flow.work} if body is None else body, **sent)

    return posted


@pytest.fixture
def retry(post, flow):
    """Post a retry of the flow's work in round 1, or of the body given, with the headers given."""

    def posted(body=None, **sent):
        return post(RETRIES, {"work": flow.work, "round": 1} if body is None else body, **sent)

    return posted


@pytest.fixture
def stuck_work(flow, stuck, record):
    """The flow's work, made stuck at Release in memory, with its entries copied to PostgreSQL in
    their order."""
    raised = stuck()
    for entry in flow.record.kept:
        record.add(entry)
    return raised


@pytest.fixture
def lift(post, flow):
    """Post a lift of the flow's work's hold in round 1, or of the body given, with the headers
    given."""

    def posted(body=None, **sent):
        return post(LIFTS, {"work": flow.work, "round": 1} if body is None else body, **sent)

    return posted


@pytest.fixture
def held_work(flow, held, record):
    """Work held at Watch and report, made in memory, with its entries copied to PostgreSQL in their
    order under the flow's work's name."""
    for entry in held.flow.record.kept:
        record.add(replace(entry, work=flow.work))
    return held
