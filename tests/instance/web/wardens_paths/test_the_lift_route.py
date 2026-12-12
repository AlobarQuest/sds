"""The Warden's lift on the instance's web application: `POST /lifts` gives `lift_the_hold` the
work's name, the Warden's login token, and the instance's time, and answers with the client's paths'
statuses (HQ decisions D-128 and D-156). The body names the held round, so a lift of one round's
hold never lifts another's (rule 21), and a round that isn't a whole number from 1 is refused
(rule 30). Held work the Warden closed is lifted as other held work is.
"""

import logging
import secrets
from dataclasses import replace
from datetime import timedelta

import pytest

from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED
from sds.orchestrator.close_the_work import CloseArrival, close_the_work
from sds.orchestrator.entries import Closed, Lifted
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.conftest import CantCheck
from tests.instance.web.wardens_paths.conftest import LIFTS
from tests.orchestrator.close.conftest import WHO_CLOSED, KnowsOneToken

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
        LIFTS, json={"work": flow.work, "round": 1}, headers=headers()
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
    responses = [lift(), lift(), lift({"work": flow.work, "round": 1, "other": token.reveal()})]
    written = " ".join(response.text for response in responses)
    out, err = capsys.readouterr()
    written += out + err + caplog.text
    assert [response.status_code for response in responses] == [200, 400, 400]
    assert LIFTS in written
    assert flow.work not in written
    assert token.reveal() not in written


NOT_A_REQUEST = (400, {"taken": "refused", "refusal": "NOT_A_REQUEST"})


@pytest.mark.parametrize("round", [0, -1, "1", 1.5, True, None, [1]])
def test_a_round_that_isnt_a_whole_number_from_1_is_refused(lift, flow, held_work, record, round):
    assert answered(lift({"work": flow.work, "round": round})) == NOT_A_REQUEST
    assert lifts_of(record, flow.work) == []


def test_a_lift_with_no_round_is_refused(lift, flow, held_work, record):
    assert answered(lift({"work": flow.work})) == NOT_A_REQUEST
    assert lifts_of(record, flow.work) == []


def test_a_lift_of_another_rounds_hold_is_refused_as_cant_lift(lift, flow, held_work, record):
    assert answered(lift({"work": flow.work, "round": 2})) == CANT_LIFT
    assert lifts_of(record, flow.work) == []


def test_held_work_the_warden_closed_is_lifted(lift, flow, held_work, record):
    """The close is made in memory, past Watch and report's limit, and copied to the record."""
    held = held_work.flow
    closer = SecretValue(f"made-up-{secrets.token_hex(16)}")
    past = held_work.arrival() + held.limits.of(Stage.WATCH_AND_REPORT) + timedelta(seconds=1)
    closing = CloseArrival(held.work, closer, past)
    assert close_the_work(held.record, KnowsOneToken(closer), closing, limits=held.limits) == STORED
    [closed] = held.of(Closed)
    record.add(replace(closed, work=flow.work))

    assert answered(lift()) == (200, {"taken": "stored"})
    [entry] = lifts_of(record, flow.work)
    assert (entry.stage, entry.round, entry.by) == (Stage.WATCH_AND_REPORT, 1, WHO_CLOSED)
    assert answered(lift()) == CANT_LIFT
