"""Rule 23, the Warden's path's part: no reply, log line, or alert of `POST /closes` repeats
Change Manager's credential, the Warden's login token, or the work's name, whatever the answer.

Each is made when the tests run. Each case below sends them, or puts one where it doesn't belong,
and everything written while it ran is searched for all three.
"""

import logging

import pytest

from sds.orchestrator.entries import Cancelled
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.conftest import CantCheck


class RaisesWithTheSecrets:
    """A record whose every call raises an error whose message holds every value searched for."""

    def __init__(self, *searched_for):
        self.message = " ".join(searched_for)

    def entries(self, work):
        raise ConnectionError(self.message)

    def add(self, entry):
        raise ConnectionError(self.message)


def everything_written(response, hub, capsys, caplog):
    captured = capsys.readouterr()
    return "\n".join(
        [
            response.text,
            str(response.headers),
            repr(hub.sent),
            captured.out,
            captured.err,
            caplog.text,
        ]
    )


@pytest.fixture
def searched_for(credential_text, token, came):
    return [credential_text, token.reveal(), came.work]


@pytest.fixture
def cases(close, headers, application_with, record, searched_for, token, came):
    """Each case sends the values searched for and gives back the response."""
    credential_text, _, work = searched_for
    raising = RaisesWithTheSecrets(*searched_for)
    sent = headers()

    def cancelled_first():
        record.add(Cancelled(work=work, stage=Stage.PROPOSE, round=1, by=came.client, at=came.now))
        return close()

    def closed_twice():
        close()
        return close()

    return {
        "a close stored": close,
        "a close refused": closed_twice,
        "a cancelled work": cancelled_first,
        "the token as the work": lambda: close({"work": token.reveal()}),
        "the credential as the work": lambda: close({"work": credential_text}),
        "the work with another field": lambda: close({"work": work, "other": token.reveal()}),
        "a wrong credential": lambda: close(sent_headers=headers(credential=token.reveal())),
        "the credential as the token": lambda: close(
            sent_headers=headers(authorization=f"Bearer {credential_text}")
        ),
        "a non-bearer token": lambda: close(sent_headers=headers(authorization=token.reveal())),
        "couldn't check the token": lambda: application_with(wardens_checker=CantCheck()).post(
            "/closes", json={"work": work}, headers=sent
        ),
        "a record that raises": lambda: application_with(record=raising).post(
            "/closes", json={"work": work}, headers=sent
        ),
    }


CASES = [
    "a close stored",
    "a close refused",
    "a cancelled work",
    "the token as the work",
    "the credential as the work",
    "the work with another field",
    "a wrong credential",
    "the credential as the token",
    "a non-bearer token",
    "couldn't check the token",
    "a record that raises",
]


def test_rule_23_every_case_is_run(cases):
    assert sorted(cases) == sorted(CASES)


@pytest.mark.parametrize("case", CASES)
def test_rule_23_no_secret_or_work_name_reaches_a_reply_log_line_or_alert(
    cases, hub, capsys, caplog, searched_for, case
):
    caplog.set_level(logging.DEBUG)
    capsys.readouterr()
    response = cases[case]()
    written = everything_written(response, hub, capsys, caplog)
    for value in searched_for:
        assert value not in written
    assert "Traceback" not in written


def test_rule_23_a_server_errors_alert_holds_no_secret_or_work_name(
    application_with, headers, hub, capsys, caplog, searched_for
):
    caplog.set_level(logging.DEBUG)

    def clock():
        raise RuntimeError(" ".join(searched_for))

    response = application_with(clock=clock).post(
        "/closes", json={"work": searched_for[2]}, headers=headers()
    )
    assert response.status_code == 500
    [sent] = hub.sent
    assert "RuntimeError" in sent["title"]
    written = everything_written(response, hub, capsys, caplog)
    for value in searched_for:
        assert value not in written


@pytest.fixture
def lift_cases(lift, headers, application_with, token, credential_text, flow, held_work):
    """Each case of `POST /lifts` sends the held work's name, the token, and the credential."""
    sent = headers()

    def lifted_twice():
        lift()
        return lift()

    return {
        "a lift stored": lift,
        "a lift refused": lifted_twice,
        "the token as the work": lambda: lift({"work": token.reveal(), "round": 1}),
        "the token as the round": lambda: lift({"work": flow.work, "round": token.reveal()}),
        "the work with another field": lambda: lift(
            {"work": flow.work, "round": 1, "other": token.reveal()}
        ),
        "a wrong credential": lambda: lift(sent_headers=headers(credential=token.reveal())),
        "couldn't check the token": lambda: application_with(wardens_checker=CantCheck()).post(
            "/lifts", json={"work": flow.work, "round": 1}, headers=sent
        ),
    }


LIFT_CASES = [
    "a lift stored",
    "a lift refused",
    "the token as the work",
    "the token as the round",
    "the work with another field",
    "a wrong credential",
    "couldn't check the token",
]


@pytest.mark.parametrize("case", LIFT_CASES)
def test_rule_23_no_lift_puts_a_secret_or_the_work_name_in_a_reply_log_line_or_alert(
    lift_cases, hub, capsys, caplog, credential_text, token, flow, record, case
):
    caplog.set_level(logging.DEBUG)
    capsys.readouterr()
    response = lift_cases[case]()
    written = everything_written(response, hub, capsys, caplog)
    for value in (credential_text, token.reveal(), flow.work):
        assert value not in written
    assert "Traceback" not in written
    kept = repr(list(record.entries(flow.work)))
    assert credential_text not in kept
    assert token.reveal() not in kept
