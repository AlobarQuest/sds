"""Rule 23, the acceptance's part of `POST /answers`: no response or log line holds the login token,
the reason, or the work's name as it arrived, whatever the answer (Code Brain 5)."""

import logging

import pytest

from tests.instance.web.client_paths.acceptance.conftest import ANSWERS
from tests.orchestrator.not_accepted.conftest import REASON
from tests.release.acceptance.conftest import CASES, waits

ROUTES_LINE = "client path answered"


def everything_written(response, capsys, caplog):
    captured = capsys.readouterr()
    return "\n".join(
        [response.text, str(response.headers), captured.out, captured.err, caplog.text]
    )


def not_accepting(acceptance_body, **changes):
    return acceptance_body(answer="not_accept", reason=REASON) | changes


SENT = {
    "stored": {},
    "a reason with accept": {"answer": "accept"},
    "the token in the reason": {},
    "an unknown field": {"by": REASON},
    "a wrong token": {},
    "the round as text": {"round": "1"},
}


def nothing_held(flow, token, response, capsys, caplog):
    written = everything_written(response, capsys, caplog)
    assert ROUTES_LINE in written
    for held in (token.reveal(), REASON, flow.work):
        assert held not in written


@pytest.mark.parametrize("case", SENT.keys())
def test_rule_23_nothing_written_holds_the_token_the_reason_or_the_name(
    flow, post, acceptance_body, token, wrong_token, capsys, caplog, case
):
    waits(flow)
    capsys.readouterr()
    caplog.clear()
    caplog.set_level(logging.DEBUG)
    body = not_accepting(acceptance_body, **SENT[case])
    if case == "the token in the reason":
        body["reason"] = f"see {token.reveal()}"
    headers = wrong_token if case == "a wrong token" else None
    nothing_held(flow, token, post(ANSWERS, body, sent_headers=headers), capsys, caplog)


@pytest.mark.parametrize("case", CASES.keys(), ids=[str(case) for case in CASES])
def test_rule_23_a_case_the_client_cant_answer_writes_none_of_them(
    flow, post, acceptance_body, token, capsys, caplog, case
):
    setup, round, answer = CASES[case]
    setup(flow)
    capsys.readouterr()
    caplog.clear()
    caplog.set_level(logging.DEBUG)
    body = acceptance_body(round=round, answer=answer.value)
    if answer.value == "not_accept":
        body |= {"reason": REASON}
    nothing_held(flow, token, post(ANSWERS, body), capsys, caplog)
