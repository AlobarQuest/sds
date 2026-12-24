"""The Warden's retry of a request at Propose whose drafts all failed: who may be retried, what the
act adds, and what each refusal says. While SDS takes no change requests, a retry changes nothing
about that."""

import secrets

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.intake.change_requests import ChangeRequests
from sds.orchestrator.calls import Reply
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Cancelled, Closed, Outcome, Replied, Retried
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from sds.propose.draft_tries import MOST_TRIES
from sds.propose.stage import DRAFT_CALL
from tests.orchestrator.close.conftest import WHO_CLOSED, KnowsOneToken
from tests.orchestrator.conftest import InMemoryRecord
from tests.propose.draft.conftest import reply
from tests.propose.retried.conftest import (
    failed_request,
    goes_past_its_limit,
    numbers,
    place_of,
)
from tests.propose.station.conftest import MODEL, WORDS, ScriptedModel, replied


def failing(tries=MOST_TRIES, sends=MOST_TRIES * 2):
    """A request whose drafts all failed, past its limit, and its model, which fails `sends` times
    in all and then gives a draft that can be used."""
    model = ScriptedModel(*(replied(WORDS) for _ in range(sends)), replied(reply()))
    flow = failed_request(InMemoryRecord(), model, tries)
    goes_past_its_limit(flow)
    return flow, model


def refused_as(answer, why):
    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.CANT_RETRY)
    assert answer.reason.endswith(why.value)


def test_a_request_whose_drafts_failed_is_retried_until_a_draft_can_be_used(retry):
    flow, _model = failing()
    for given in (1, 2):
        assert retry(flow) == STORED
        entry = flow.record.kept[-1]
        assert type(entry) is Retried
        assert (entry.by, entry.stage, entry.round) == (WHO_CLOSED, Stage.PROPOSE, 1)
        assert (entry.at, entry.call_name) == (flow.now, str(MOST_TRIES * given))
        if given == 1:
            for _ in range(MOST_TRIES + 2):
                flow.step()
            assert numbers(flow.record, flow.work) == list(range(1, MOST_TRIES * 2 + 1))
            goes_past_its_limit(flow)
    assert flow.step().kind is StepKind.REPLIED
    assert numbers(flow.record, flow.work) == list(range(1, MOST_TRIES * 2 + 2))


def test_the_retry_counts_the_tries_the_setting_gives(retry):
    flow, _model = failing(tries=1)
    flow.draft_tries = 2
    refused_as(retry(flow), CantRetry.TRIES_LEFT)
    flow.draft_tries = 1
    assert retry(flow) == STORED
    assert flow.of(Retried)[0].call_name == "1"


def test_a_request_with_tries_left_since_its_last_retry_is_refused(retry):
    flow, _model = failing()
    assert retry(flow) == STORED
    flow.step()
    goes_past_its_limit(flow)
    refused_as(retry(flow), CantRetry.TRIES_LEFT)
    assert len(flow.of(Retried)) == 1


def test_a_request_within_its_limit_is_refused(retry):
    flow, _model = failing()
    flow.now = flow.start
    refused_as(retry(flow), CantRetry.NOT_STUCK_OR_WAITING)
    assert flow.of(Retried) == []


def test_a_request_with_a_reply_kept_is_refused(retry):
    flow, _model = failing()
    place = {"work": flow.work, "stage": Stage.PROPOSE, "round": 1, "at": flow.now}
    flow.record.add(Replied(**place, by=MODEL, call_name=DRAFT_CALL, reply=Reply(MODEL, reply())))
    refused_as(retry(flow), CantRetry.A_REPLY_IS_KEPT)
    assert flow.of(Retried) == []


@pytest.mark.parametrize(
    ("kind", "by", "why"),
    [(Closed, "warden", CantRetry.CLOSED), (Cancelled, "client", CantRetry.CANCELLED)],
)
def test_a_request_that_ended_is_refused(retry, kind, by, why):
    flow, _model = failing()
    ended = kind(work=flow.work, stage=Stage.PROPOSE, round=1, by=getattr(flow, by), at=flow.now)
    flow.record.add(ended)
    refused_as(retry(flow), why)
    assert flow.of(Retried) == []


def test_a_login_that_isnt_the_wardens_is_refused(retry):
    flow, _model = failing()
    knows_another = KnowsOneToken(SecretValue(f"made-up-{secrets.token_hex(16)}"))
    answer = retry(flow, by=knows_another)
    assert (answer.taken, answer.refusal) == (Taken.REFUSED, Refusal.LOGIN_REFUSED)
    assert flow.of(Retried) == []


def test_a_retried_request_is_still_refused_while_no_change_requests_are_taken(retry):
    flow, model = failing()
    assert retry(flow) == STORED
    flow.change_requests = ChangeRequests.REFUSED
    assert flow.run().kind is StepKind.FINISHED
    assert flow.lines()[1] == (Stage.PROPOSE, 1, Outcome.NOTHING_NEEDED)
    assert len(model.sent) == MOST_TRIES


def test_a_request_already_refused_at_propose_isnt_retried(retry):
    flow, model = failing()
    flow.change_requests = ChangeRequests.REFUSED
    flow.step()
    place = place_of(flow)
    assert (place.stage, place.line is not None) == (Stage.PROPOSE, True)
    refused_as(retry(flow), CantRetry.NOT_STUCK_OR_WAITING)
    assert flow.of(Retried) == []
    assert len(model.sent) == MOST_TRIES
