"""The Warden's lift on the instance's web application: `POST /lifts` gives `lift_the_hold` the
work's name, the Warden's login token, and the instance's time, and answers with the client's paths'
statuses (HQ decisions D-128 and D-156).
"""

import logging

from sds.orchestrator.entries import Lifted
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.conftest import CantCheck
from tests.instance.web.wardens_paths.conftest import LIFTS
from tests.orchestrator.close.conftest import WHO_CLOSED

CANT_LIFT = (400, {"taken": "refused", "refusal": "CANT_LIFT"})


def answered(response):
    return response.status_code, response.json()


def lifts_of(record, work):
    return [entry for entry in record.entries(work) if type(entry) is Lifted]


def test_held_work_is_lifted(lift, flow, held_work, record):
    assert answered(lift()) == (200, {"taken": "stored"})
    [entry] = lifts_of(record, flow.work)
    assert (entry.stage, entry.round, entry.by) == (Stage.WATCH_AND_REPORT, 1, WHO_CLOSED)


def test_a_second_lift_is_refused_as_cant_lift(lift, flow, held_work, record):
    lift()
    assert answered(lift()) == CANT_LIFT
    assert len(lifts_of(record, flow.work)) == 1


def test_work_that_isnt_held_is_refused_as_cant_lift(lift, at_decide, record):
    assert answered(lift()) == CANT_LIFT
    assert lifts_of(record, at_decide.work) == []


def test_a_checker_that_couldnt_check_is_503_and_adds_nothing(
    application_with, headers, flow, held_work, record
):
    response = application_with(wardens_checker=CantCheck()).post(
        LIFTS, json={"work": flow.work}, headers=headers()
    )
    assert answered(response) == (503, {"taken": "couldn't check"})
    assert lifts_of(record, flow.work) == []


def test_a_wrong_credential_is_refused_before_the_token(
    lift, headers, flow, held_work, record, wardens_checker
):
    response = lift(sent_headers=headers(credential="made-up-credential-that-doesnt-open"))
    assert response.status_code == 403
    assert wardens_checker.asked == []
    assert lifts_of(record, flow.work) == []


def test_no_reply_or_log_line_repeats_the_work_or_the_token(
    lift, flow, held_work, token, capsys, caplog
):
    caplog.set_level(logging.DEBUG)
    responses = [lift(), lift(), lift({"work": flow.work, "other": token.reveal()})]
    written = " ".join(response.text for response in responses)
    out, err = capsys.readouterr()
    written += out + err + caplog.text
    assert [response.status_code for response in responses] == [200, 400, 400]
    assert LIFTS in written
    assert flow.work not in written
    assert token.reveal() not in written
