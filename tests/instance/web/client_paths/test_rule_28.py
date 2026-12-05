"""Rule 28, the client's paths' part: a call that's refused, or that couldn't check, adds no row to
the record, and a resend of a stored one adds none either."""

import pytest

from tests.instance.web.client_paths.conftest import CantCheck


@pytest.mark.parametrize(
    "changes", [{"number": 2}, {"answer": "maybe"}, {"by": "someone"}, {"reason": "\x00"}]
)
def test_rule_28_a_refused_answer_adds_no_row(post, answer_body, at_decide, database, changes):
    rows = database.rows(at_decide.work)
    assert post("/answers", answer_body(**changes)).json()["taken"] == "refused"
    assert database.rows(at_decide.work) == rows


def test_rule_28_an_answer_that_couldnt_check_adds_no_row(
    application_with, answer_body, headers, at_decide, database
):
    rows = database.rows(at_decide.work)
    response = application_with(checker=CantCheck()).post(
        "/answers", json=answer_body(), headers=headers()
    )
    assert response.status_code == 503
    assert database.rows(at_decide.work) == rows


def test_rule_28_an_answer_without_the_credential_adds_no_row(
    post, answer_body, headers, at_decide, database
):
    rows = database.rows(at_decide.work)
    response = post("/answers", answer_body(), sent_headers=headers(credential=None))
    assert response.status_code == 403
    assert database.rows(at_decide.work) == rows


@pytest.mark.parametrize("changes", [{"member": "not-a-member"}, {"text": ""}])
def test_rule_28_a_refused_request_adds_no_row(post, request_body, database, changes):
    body = request_body(**changes)
    assert post("/requests", body).json()["taken"] == "refused"
    assert database.rows(body["name"]) == []


@pytest.mark.parametrize("change", ["checker", "credential"])
def test_rule_28_a_request_that_couldnt_check_or_lacks_the_credential_adds_no_row(
    application_with, post, request_body, headers, database, change
):
    body = request_body()
    if change == "checker":
        response = application_with(checker=CantCheck()).post(
            "/requests", json=body, headers=headers()
        )
    else:
        response = post("/requests", body, sent_headers=headers(credential="made-up-wrong"))
    assert response.status_code in {403, 503}
    assert database.rows(body["name"]) == []


def test_rule_28_a_resent_request_adds_no_row(post, request_body, database):
    body = request_body()
    post("/requests", body)
    rows = database.rows(body["name"])
    assert len(rows) == 1
    assert post("/requests", body).json() == {"taken": "stored"}
    assert database.rows(body["name"]) == rows
