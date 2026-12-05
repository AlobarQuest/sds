"""`POST /requests`: stored (200), refused by name (400), or couldn't check (503), on the PostgreSQL
record, with a login checker that knows one token and a client with one member."""

import secrets

import pytest

from sds.members_and_directives.coverage import Unread
from sds.orchestrator.entries import Moved, Requested
from sds.orchestrator.stages import Stage
from tests.decide.conftest import WHO_ANSWERED
from tests.instance.web.client_paths.conftest import MEMBER, CantCheck

REQUESTS = "/requests"


def test_a_request_is_stored_naming_the_person_and_the_portfolios_member(
    post, request_body, record, portfolio, flow
):
    body = request_body()
    response = post(REQUESTS, body)
    assert (response.status_code, response.json()) == (200, {"taken": "stored"})
    [entry] = record.entries(body["name"])
    assert type(entry) is Requested
    assert (entry.by, entry.text, entry.at) == (WHO_ANSWERED, body["text"], flow.now)
    assert (entry.client, entry.member) == (portfolio.client.name, MEMBER)


def test_a_request_sent_again_is_stored_and_adds_nothing(post, request_body, database):
    body = request_body()
    assert post(REQUESTS, body).status_code == 200
    rows = database.rows(body["name"])
    again = post(REQUESTS, body)
    assert (again.status_code, again.json()) == (200, {"taken": "stored"})
    assert database.rows(body["name"]) == rows


@pytest.mark.parametrize(
    ("changes", "refusal"),
    [
        ({"member": "not-a-member"}, "NOT_A_MEMBER"),
        ({"name": "reported fact: backup"}, "A_FACTS_NAME"),
        ({"text": ""}, "NOT_A_REQUEST"),
        ({"text": None}, "NOT_A_REQUEST"),
        ({"member": 1}, "NOT_A_REQUEST"),
        ({"name": ["a"]}, "NOT_A_REQUEST"),
        ({"client": "another client"}, "NOT_A_REQUEST"),
        ({"text": "t" * 65_537}, "CANT_BE_KEPT"),
        ({"name": "n" * 513}, "CANT_BE_KEPT"),
        ({"text": "a NUL \x00 here"}, "CANT_BE_KEPT"),
    ],
)
def test_a_request_the_path_refuses_is_refused_by_name_and_adds_nothing(
    post, request_body, record, changes, refusal
):
    body = request_body(**changes)
    response = post(REQUESTS, body)
    assert response.status_code == 400
    assert response.json() == {"taken": "refused", "refusal": refusal}
    if isinstance(body["name"], str) and len(body["name"]) <= 512:
        assert record.entries(body["name"]) == ()


def test_a_request_without_a_field_is_refused(post, request_body):
    body = request_body()
    del body["member"]
    assert post(REQUESTS, body).json() == {"taken": "refused", "refusal": "NOT_A_REQUEST"}


def test_a_text_that_holds_the_token_is_refused_as_a_secret(post, request_body, token):
    response = post(REQUESTS, request_body(text=f"here: {token.reveal()}"))
    assert response.json() == {"taken": "refused", "refusal": "A_SECRET"}


def test_a_different_text_under_a_stored_name_is_refused(post, request_body):
    assert post(REQUESTS, request_body()).status_code == 200
    response = post(REQUESTS, request_body(text="Another text."))
    assert response.json() == {"taken": "refused", "refusal": "ANOTHER_REQUEST"}


def test_the_name_of_a_work_no_request_started_is_refused(post, request_body, record, flow):
    name = f"work-{secrets.token_hex(6)}"
    record.add(Moved(work=name, stage=Stage.INTAKE, round=1, by=flow.instance, at=flow.now))
    response = post(REQUESTS, request_body(name=name))
    assert response.json() == {"taken": "refused", "refusal": "ANOTHER_WORK"}
    assert [type(entry) for entry in record.entries(name)] == [Moved]


@pytest.mark.parametrize("content", [b"{", b'"a text"', b'{"name": "a", "name": "b"}'])
def test_a_body_that_isnt_one_json_object_is_refused_as_not_a_request(post, content):
    response = post(REQUESTS, content=content)
    assert (response.status_code, response.json()) == (
        400,
        {"taken": "refused", "refusal": "NOT_A_REQUEST"},
    )


def test_a_checker_that_couldnt_check_gives_503(application_with, request_body, headers, record):
    body = request_body()
    response = application_with(checker=CantCheck()).post(REQUESTS, json=body, headers=headers())
    assert (response.status_code, response.json()) == (503, {"taken": "couldn't check"})
    assert record.entries(body["name"]) == ()


def test_members_that_cant_be_read_give_503(application_with, request_body, headers, record):
    body = request_body()
    unread = application_with(members=lambda: Unread("the made-up portfolio is down"))
    response = unread.post(REQUESTS, json=body, headers=headers())
    assert (response.status_code, response.json()) == (503, {"taken": "couldn't check"})
    assert record.entries(body["name"]) == ()


def test_members_that_raise_give_503_not_a_server_error(
    application_with, request_body, headers, hub, capsys
):
    def broken():
        raise ConnectionError("made-up: the members couldn't be read")

    response = application_with(members=broken).post(
        REQUESTS, json=request_body(), headers=headers()
    )
    assert (response.status_code, response.json()) == (503, {"taken": "couldn't check"})
    assert hub.sent == []
    [line] = [line for line in capsys.readouterr().out.splitlines() if "members unread" in line]
    assert "error_type=ConnectionError" in line
    assert "made-up" not in line
