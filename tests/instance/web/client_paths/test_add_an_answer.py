"""`POST /answers`: stored (200), refused by name (400), or couldn't check (503), on the PostgreSQL
record, with a login checker that knows one token."""

import logging
from datetime import datetime

import pytest

from sds.orchestrator.entries import Answered
from tests.decide.conftest import WHO_ANSWERED
from tests.instance.web.client_paths.conftest import CantCheck

ANSWERS = "/answers"


def answered(record, flow):
    return [entry for entry in record.entries(flow.work) if type(entry) is Answered]


def test_an_answer_is_stored_naming_the_person_the_checker_names(
    at_decide, post, answer_body, record
):
    response = post(ANSWERS, answer_body())
    assert (response.status_code, response.json()) == (200, {"taken": "stored"})
    [entry] = answered(record, at_decide)
    assert entry.by == WHO_ANSWERED
    assert entry.at == at_decide.now


def test_an_answer_sent_again_is_stored_and_adds_nothing(at_decide, post, answer_body, database):
    assert post(ANSWERS, answer_body()).status_code == 200
    rows = database.rows(at_decide.work)
    again = post(ANSWERS, answer_body())
    assert (again.status_code, again.json()) == (200, {"taken": "stored"})
    assert database.rows(at_decide.work) == rows


@pytest.mark.parametrize(
    ("changes", "refusal"),
    [
        ({"work": "no-work-goes-by-this-name"}, "NO_SUCH_WORK"),
        ({"fingerprint": "sha256:" + "0" * 64}, "NOT_THE_VERSION"),
        ({"number": 2}, "CANT_ANSWER"),
        ({"number": 0}, "NOT_AN_ANSWER"),
        ({"number": True}, "NOT_AN_ANSWER"),
        ({"number": "1"}, "NOT_AN_ANSWER"),
        ({"work": ""}, "NOT_AN_ANSWER"),
        ({"work": 7}, "NOT_AN_ANSWER"),
        ({"answer": "maybe"}, "NOT_AN_ANSWER"),
        ({"fingerprint": "0" * 64}, "NOT_AN_ANSWER"),
        ({"fingerprint": "sha256:not-hex"}, "NOT_AN_ANSWER"),
        ({"reason": 3}, "NOT_AN_ANSWER"),
        ({"by": "someone else"}, "NOT_AN_ANSWER"),
        ({"reason": "x" * 65_537}, "CANT_BE_KEPT"),
        ({"reason": "a NUL \x00 here"}, "CANT_BE_KEPT"),
        ({"work": "w" * 513}, "CANT_BE_KEPT"),
    ],
)
def test_an_answer_the_path_refuses_is_refused_by_name_and_adds_nothing(
    at_decide, post, answer_body, record, changes, refusal
):
    response = post(ANSWERS, answer_body(**changes))
    assert response.status_code == 400
    assert response.json() == {"taken": "refused", "refusal": refusal}
    assert answered(record, at_decide) == []


def test_a_reason_that_holds_the_token_is_refused_as_a_secret(at_decide, post, answer_body, token):
    response = post(ANSWERS, answer_body(reason=f"my token is {token.reveal()}"))
    assert response.json() == {"taken": "refused", "refusal": "A_SECRET"}


def test_a_second_different_answer_is_refused_and_the_first_stays(
    at_decide, post, answer_body, record
):
    assert post(ANSWERS, answer_body()).status_code == 200
    response = post(ANSWERS, answer_body(answer="refuse"))
    assert response.json() == {"taken": "refused", "refusal": "ANOTHER_ANSWER"}
    [entry] = answered(record, at_decide)
    assert entry.answer.value == "approve"


@pytest.mark.parametrize("content", [b"not json", b"[1, 2]", b'{"work": "a", "work": "b"}', b""])
def test_a_body_that_isnt_one_json_object_is_refused_as_not_an_answer(post, at_decide, content):
    response = post(ANSWERS, content=content)
    assert response.status_code == 400
    assert response.json() == {"taken": "refused", "refusal": "NOT_AN_ANSWER"}


def test_a_token_the_checker_refuses_is_refused_as_its_login(post, answer_body, headers, at_decide):
    response = post(ANSWERS, answer_body(), sent_headers=headers(authorization="Bearer other"))
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "LOGIN_REFUSED"},
    )


def test_a_checker_that_couldnt_check_gives_503_and_adds_nothing(
    application_with, answer_body, headers, at_decide, record
):
    response = application_with(checker=CantCheck()).post(
        ANSWERS, json=answer_body(), headers=headers()
    )
    assert (response.status_code, response.json()) == (503, {"taken": "couldn't check"})
    assert answered(record, at_decide) == []


def test_a_record_that_cant_be_read_gives_503(application_with, answer_body, headers):
    class Unreadable:
        def entries(self, work):
            raise ConnectionError("made-up: the database is down")

        def add(self, entry):
            raise AssertionError("never reached")

    response = application_with(record=Unreadable()).post(
        ANSWERS, json=answer_body(), headers=headers()
    )
    assert (response.status_code, response.json()) == (503, {"taken": "couldn't check"})


def test_the_log_line_names_the_path_the_case_and_the_refusal_only(
    post, answer_body, at_decide, capsys, caplog
):
    caplog.set_level(logging.DEBUG)
    response = post(ANSWERS, answer_body(number=2))
    out = capsys.readouterr().out
    [line] = [line for line in out.splitlines() if "client path answered" in line]
    assert "path=/answers" in line
    assert "taken=refused" in line
    assert "refusal=CANT_ANSWER" in line
    assert f"request_id={response.headers['X-Request-ID']}" in line
    assert "reason" not in line
    assert at_decide.work not in line


@pytest.mark.parametrize("path", [ANSWERS, "/requests"])
@pytest.mark.parametrize("given", ["no zone", "not a time"])
def test_a_clock_without_a_zone_is_the_instances_fault_and_couldnt_check(
    application_with, answer_body, request_body, headers, at_decide, path, given
):
    at = datetime(2026, 1, 1) if given == "no zone" else "2026-01-01"
    body = answer_body() if path == ANSWERS else request_body()
    response = application_with(clock=lambda: at).post(path, json=body, headers=headers())
    assert (response.status_code, response.json()) == (503, {"taken": "couldn't check"})
