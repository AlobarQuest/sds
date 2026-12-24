"""Rule 30, the Warden's retry: what arrives is checked before it's used, and a wrong field is
refused by name, never by its value. The call name it retries comes from the record, never from
what arrived."""

from datetime import datetime

import pytest

from sds.intake.answers import Refusal, Taken
from sds.intake.keeping import KEY_TEXT_BYTES
from sds.orchestrator.close_the_work import CloseArrival
from sds.orchestrator.retry_the_work import retry_the_work
from tests.orchestrator.retry.conftest import retries_of


def test_rule_30_what_isnt_a_retry_is_refused(flow, checker):
    answer = retry_the_work(
        flow.record, checker, {"work": flow.work}, limits=flow.limits, draft_tries=flow.draft_tries
    )
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert "dict" in answer.reason


def test_rule_30_a_close_is_never_taken_as_a_retry(flow, stuck, checker, token):
    stuck()
    answer = retry_the_work(
        flow.record,
        checker,
        CloseArrival(flow.work, token, flow.now),
        limits=flow.limits,
        draft_tries=flow.draft_tries,
    )
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert retries_of(flow) == []


def test_rule_30_a_token_that_isnt_a_secrets_value_is_refused(flow, retry, arrival):
    answer = retry(arrival(token="a token"))
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert "a token" not in answer.reason


@pytest.mark.parametrize(
    ("field", "value", "refusal", "said"),
    [
        ("work", "", Refusal.NOT_A_REQUEST, "its name"),
        ("work", "   ", Refusal.NOT_A_REQUEST, "its name"),
        ("work", 7, Refusal.NOT_A_REQUEST, "its name"),
        ("work", "w" * (KEY_TEXT_BYTES + 1), Refusal.CANT_BE_KEPT, "its name"),
        ("work", "é" * (KEY_TEXT_BYTES // 2 + 1), Refusal.CANT_BE_KEPT, "its name"),
        ("work", "work\x00", Refusal.CANT_BE_KEPT, "its name"),
        ("work", "work\ud800", Refusal.CANT_BE_KEPT, "its name"),
        ("at", datetime(2026, 1, 1), Refusal.NOT_A_REQUEST, "its time"),
        ("at", "2026-01-01", Refusal.NOT_A_REQUEST, "its time"),
    ],
)
def test_rule_30_a_wrong_field_is_refused_by_name(
    flow, stuck, retry, arrival, field, value, refusal, said
):
    stuck()
    answer = retry(arrival(**{field: value}))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is refusal
    assert said in answer.reason
    assert retries_of(flow) == []


@pytest.mark.parametrize("round", [None, 0, -1, "1", 1.0, True])
def test_rule_30_a_round_that_isnt_a_whole_number_from_1_is_refused_and_adds_nothing(
    flow, stuck, retry, arrival, round
):
    stuck()
    answer = retry(arrival(round=round))
    assert answer.reason == f"{Refusal.NOT_A_REQUEST.value}: its round is wrong or blank"
    assert retries_of(flow) == []


def test_rule_30_the_token_is_checked_before_the_round(flow, stuck, retry, arrival):
    stuck()
    answer = retry(arrival(token="a token", round=0))
    assert answer.reason == f"{Refusal.NOT_A_REQUEST.value}: its login token isn't a secret's value"


def test_rule_30_a_name_is_used_as_it_arrived_and_never_trimmed(flow, stuck, retry, arrival):
    stuck()
    answer = retry(arrival(work=f" {flow.work}"))
    assert answer.refusal is Refusal.NO_SUCH_WORK
    assert retries_of(flow) == []


def test_rule_30_the_retried_call_name_is_the_stuck_entrys_from_the_record(flow, stuck, retry):
    raised = stuck("a-call-name-only-the-record-holds")
    retry()
    assert [entry.call_name for entry in retries_of(flow)] == [raised.call_name]
