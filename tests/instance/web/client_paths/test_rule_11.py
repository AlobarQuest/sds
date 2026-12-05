"""Rule 11, the client's paths' part: the record names who acted, the person the login checker
names. Change Manager's credential is never who acted, and nothing in the body can name anyone."""

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answered
from tests.decide.conftest import WHO_ANSWERED


def test_rule_11_an_answer_names_the_person_the_checker_names(post, answer_body, at_decide, record):
    assert post("/answers", answer_body()).json() == {"taken": "stored"}
    [entry] = [entry for entry in record.entries(at_decide.work) if type(entry) is Answered]
    assert entry.by == WHO_ANSWERED
    assert entry.by.kind is ActorKind.PERSON_AT_THE_CLIENT


def test_rule_11_a_request_names_the_person_the_checker_names(post, request_body, record):
    body = request_body()
    assert post("/requests", body).json() == {"taken": "stored"}
    [entry] = record.entries(body["name"])
    assert entry.by == WHO_ANSWERED


@pytest.mark.parametrize("field", ["by", "who", "login", "actor"])
def test_rule_11_a_body_that_names_who_acted_is_refused(
    post, answer_body, request_body, at_decide, field
):
    answer = post("/answers", answer_body(**{field: "the Warden"}))
    request = post("/requests", request_body(**{field: "the Warden"}))
    assert answer.json() == {"taken": "refused", "refusal": "NOT_AN_ANSWER"}
    assert request.json() == {"taken": "refused", "refusal": "NOT_A_REQUEST"}
