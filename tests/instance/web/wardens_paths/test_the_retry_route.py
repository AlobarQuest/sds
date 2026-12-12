"""The Warden's retry on the instance's web application: `POST /retries` gives `retry_the_work` the
work's name, the Warden's login token, and the instance's time, and answers with the client's paths'
statuses (HQ decisions D-127, D-128, and D-131).
"""

import logging

from sds.orchestrator.entries import Retried
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.conftest import CantCheck
from tests.instance.web.wardens_paths.conftest import RETRIES
from tests.orchestrator.close.conftest import WHO_CLOSED

CANT_RETRY = (400, {"taken": "refused", "refusal": "CANT_RETRY"})


def answered(response):
    return response.status_code, response.json()


def retries_of(record, work):
    return [entry for entry in record.entries(work) if type(entry) is Retried]


def test_stuck_work_is_retried(retry, flow, stuck_work, record):
    assert answered(retry()) == (200, {"taken": "stored"})
    [entry] = retries_of(record, flow.work)
    assert (entry.stage, entry.round, entry.by) == (Stage.RELEASE, stuck_work.round, WHO_CLOSED)
    assert entry.call_name == stuck_work.call_name


def test_a_second_retry_is_refused_as_cant_retry(retry, flow, stuck_work, record):
    retry()
    assert answered(retry()) == CANT_RETRY
    assert len(retries_of(record, flow.work)) == 1


def test_work_that_isnt_stuck_is_refused_as_cant_retry(retry, at_decide, record):
    assert answered(retry()) == CANT_RETRY
    assert retries_of(record, at_decide.work) == []


def test_another_field_is_refused_as_not_a_request(retry, flow, stuck_work, record):
    response = retry({"work": flow.work, "call_name": stuck_work.call_name})
    assert answered(response) == (400, {"taken": "refused", "refusal": "NOT_A_REQUEST"})
    assert retries_of(record, flow.work) == []


def test_a_checker_that_couldnt_check_is_503_and_adds_nothing(
    application_with, headers, flow, stuck_work, record
):
    response = application_with(wardens_checker=CantCheck()).post(
        RETRIES, json={"work": flow.work, "round": 1}, headers=headers()
    )
    assert answered(response) == (503, {"taken": "couldn't check"})
    assert retries_of(record, flow.work) == []


def test_a_token_the_wardens_checker_doesnt_know_is_refused_and_adds_nothing(
    retry, headers, flow, stuck_work, record, wardens_checker
):
    sent = headers(authorization="Bearer made-up-token-the-checker-doesnt-know")
    response = retry(sent_headers=sent)
    assert answered(response) == (400, {"taken": "refused", "refusal": "LOGIN_REFUSED"})
    assert len(wardens_checker.asked) == 1
    assert retries_of(record, flow.work) == []


def test_a_wrong_credential_is_refused_before_the_token(
    retry, headers, flow, stuck_work, record, wardens_checker
):
    response = retry(sent_headers=headers(credential="made-up-credential-that-doesnt-open"))
    assert response.status_code == 403
    assert wardens_checker.asked == []
    assert retries_of(record, flow.work) == []


def test_no_reply_or_log_line_repeats_the_work_or_the_token(
    retry, flow, stuck_work, token, capsys, caplog
):
    caplog.set_level(logging.DEBUG)
    responses = [retry(), retry(), retry({"work": flow.work, "other": token.reveal()})]
    written = " ".join(response.text for response in responses)
    out, err = capsys.readouterr()
    written += out + err + caplog.text
    assert [response.status_code for response in responses] == [200, 400, 400]
    assert RETRIES in written
    assert flow.work not in written
    assert token.reveal() not in written
