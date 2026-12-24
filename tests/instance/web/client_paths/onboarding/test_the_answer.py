"""The client's answer to an onboarding proposed, on `POST /answers` (D-174): what it records,
what it refuses, and what the read shows of it."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Answer
from tests.decide.conftest import WHO_ANSWERED
from tests.instance.web.client_paths.onboarding.conftest import MEMBER

STORED = (200, {"taken": "stored"})


def refused(refusal):
    return (400, {"taken": "refused", "refusal": refusal})


def answered(response):
    return (response.status_code, response.json())


def test_a_refusal_is_recorded_with_its_reason(post, onboarding_body, answers):
    body = onboarding_body(answer="refuse", reason="Not this database.")
    assert answered(post("/answers", body)) == STORED
    [answer] = answers()
    assert (answer.answer, answer.reason) == (Answer.REFUSE, "Not this database.")


def test_the_same_answer_sent_again_is_stored_and_adds_nothing(post, onboarding_body, answers):
    assert answered(post("/answers", onboarding_body())) == STORED
    assert answered(post("/answers", onboarding_body())) == STORED
    assert len(answers()) == 1


def test_a_refusal_is_final_for_its_fingerprint(post, onboarding_body, answers):
    assert answered(post("/answers", onboarding_body(answer="refuse"))) == STORED
    second = post("/answers", onboarding_body())
    assert answered(second) == refused("ANOTHER_ONBOARDING_ANSWER")
    assert [answer.answer for answer in answers()] == [Answer.REFUSE]


def test_a_new_proposal_after_a_refusal_is_answered_on_its_own(
    post, onboarding_body, answers, member_record, proposed
):
    assert answered(post("/answers", onboarding_body(answer="refuse"))) == STORED
    newer = replace(proposed, missing=())
    member_record.add(newer)
    body = onboarding_body(fingerprint=str(newer.fingerprint))
    assert answered(post("/answers", body)) == STORED
    assert [(each.fingerprint, each.answer) for each in answers()] == [
        (proposed.fingerprint, Answer.REFUSE),
        (newer.fingerprint, Answer.APPROVE),
    ]


def test_a_member_with_no_onboarding_proposed_is_refused(post, onboarding_body, answers):
    response = post("/answers", onboarding_body(member="member-never-proposed"))
    assert answered(response) == refused("NO_ONBOARDING")
    assert answers() == []


@pytest.mark.parametrize(
    "changes",
    [
        {"answer": "maybe"},
        {"fingerprint": "sha256:not-hex"},
        {"member": ""},
        {"member": 7},
        {"work": "work-1"},
    ],
    ids=["an answer", "a fingerprint", "a blank member", "a member that isn't text", "a work too"],
)
def test_an_answer_not_whole_is_refused_and_adds_nothing(post, onboarding_body, answers, changes):
    response = post("/answers", onboarding_body(**changes))
    assert answered(response) == refused("NOT_AN_ANSWER")
    assert answers() == []


def test_the_read_shows_the_onboarding_and_then_its_answer(
    client, headers, post, onboarding_body, proposed
):
    def read():
        [listed] = client.get("/record?page=1", headers=headers()).json()["onboardings"]
        shown = client.get(f"/record/onboarding?member={MEMBER.name}", headers=headers()).json()
        assert listed == {"member": MEMBER.name, "may_answer": shown["onboarding"]["may_answer"]}
        return shown["onboarding"]

    assert read() == {
        "member": MEMBER.name,
        "content": proposed.content(),
        "fingerprint": str(proposed.fingerprint),
        "answer": None,
        "may_answer": True,
    }
    post("/answers", onboarding_body(reason="Fine."))
    shown = read()
    assert (shown["answer"], shown["may_answer"]) == (
        {"answer": "approve", "reason": "Fine.", "by": WHO_ANSWERED.name},
        False,
    )


@pytest.mark.parametrize("asked", ["", "?member=member-never-proposed", "?member="])
def test_a_member_with_no_onboarding_is_refused_by_the_read(client, headers, asked):
    response = client.get(f"/record/onboarding{asked}", headers=headers())
    assert answered(response) == refused("NO_ONBOARDING")
