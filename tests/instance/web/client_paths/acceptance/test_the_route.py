"""`POST /answers` takes an acceptance when its fields hold `round`: stored (200), refused by name
(400), or couldn't check (503). Every other body is an answer to a proposal version, as before."""

import pytest

from sds.orchestrator.entries import Accepted, Answered, NotAccepted
from tests.decide.conftest import WHO_ANSWERED
from tests.instance.web.client_paths.acceptance.conftest import ANSWERS
from tests.release.acceptance.conftest import CASES, COULDNT_READ, RaisesOnRead, waits


def answers(flow):
    return [
        entry
        for entry in flow.record.entries(flow.work)
        if type(entry) in (Accepted, NotAccepted, Answered)
    ]


def said(response):
    return response.status_code, response.json()


def refused(name):
    return 400, {"taken": "refused", "refusal": name}


@pytest.mark.parametrize("answer", ["accept", "not_accept"])
def test_an_acceptance_is_stored_naming_the_person_the_checker_names(
    flow, post, acceptance_body, answer
):
    waits(flow)
    assert said(post(ANSWERS, acceptance_body(answer=answer))) == (200, {"taken": "stored"})
    [entry] = answers(flow)
    assert type(entry) is (Accepted if answer == "accept" else NotAccepted)
    assert (entry.by, entry.at, entry.round) == (WHO_ANSWERED, flow.now, 1)


def test_a_reason_is_kept_as_it_arrived(flow, post, acceptance_body):
    waits(flow)
    reason = '  not what we asked: "é", \\, and a second\nline\n'
    body = acceptance_body(answer="not_accept", reason=reason)
    assert post(ANSWERS, body).status_code == 200
    [entry] = answers(flow)
    assert entry.reason == reason


# The token first, whatever the body.


BODIES = {
    "neither shape": {"x": 1},
    "an acceptance": {"work": "w", "round": 1, "answer": "accept"},
    "round and number": {"work": "w", "round": 1, "number": 1, "answer": "accept"},
}


@pytest.mark.parametrize("body", BODIES.values(), ids=BODIES.keys())
def test_a_refused_token_is_refused_before_the_record_is_read(application_with, wrong_token, body):
    response = application_with(record=RaisesOnRead()).post(ANSWERS, json=body, headers=wrong_token)
    assert said(response) == refused("LOGIN_REFUSED")


# Which shape a body is.


REFUSED_BODIES = {
    "approve with a round": {"answer": "approve"},
    "a round and a number": {"number": 1},
    "a round and a fingerprint": {"fingerprint": "sha256:" + "0" * 64},
    "an unknown field": {"by": "someone else"},
    "the round as true": {"round": True},
    "the round as text": {"round": "1"},
    "round 0": {"round": 0},
    "a round over the largest": {"round": 2**63},
    "no answer": {"answer": None},
    "a reason with accept": {"reason": "it's right"},
    "a blank reason": {"answer": "not_accept", "reason": " "},
    "a reason that isn't text": {"answer": "not_accept", "reason": 3},
    "a blank name": {"work": ""},
}


@pytest.mark.parametrize("changes", REFUSED_BODIES.values(), ids=REFUSED_BODIES.keys())
def test_an_acceptance_the_path_refuses_is_not_an_answer_and_adds_nothing(
    flow, post, acceptance_body, changes
):
    waits(flow)
    assert said(post(ANSWERS, acceptance_body(**changes))) == refused("NOT_AN_ANSWER")
    assert answers(flow) == []


def test_a_body_with_no_round_is_an_answer_to_a_proposal_version(flow, post, acceptance_body):
    """With no `round`, the body goes to the add-an-answer path, which refuses an acceptance's
    answer as not whole."""
    waits(flow)
    body = acceptance_body()
    del body["round"]
    assert said(post(ANSWERS, body)) == refused("NOT_AN_ANSWER")
    assert answers(flow) == []


def test_an_approval_with_its_number_is_still_an_answer(at_decide, post, answer_body):
    assert said(post(ANSWERS, answer_body())) == (200, {"taken": "stored"})
    assert [type(entry) for entry in answers(at_decide)] == [Answered]


# Each case the client can't answer, by name and nothing else.


@pytest.mark.parametrize("case", CASES.keys(), ids=[str(case) for case in CASES])
def test_each_case_is_refused_or_couldnt_check_by_name(flow, post, acceptance_body, case):
    setup, round, answer = CASES[case]
    setup(flow)
    before = answers(flow)
    response = post(ANSWERS, acceptance_body(round=round, answer=answer.value))
    if case == COULDNT_READ:
        assert said(response) == (503, {"taken": "couldn't check"})
    else:
        assert said(response) == refused("CANT_ACCEPT")
    assert answers(flow) == before
