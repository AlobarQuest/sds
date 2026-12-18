"""The client's mark on `POST /answers`: stored once, and what it refuses."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.exposures import MarkedRotated
from sds.orchestrator.stages import Stage
from tests.instance.web.client_paths.exposure.conftest import AT

STORED = (200, {"taken": "stored"})


def refused(refusal):
    return (400, {"taken": "refused", "refusal": refusal})


def answered(response):
    return (response.status_code, response.json())


def test_the_same_mark_sent_again_is_stored_and_adds_nothing(post, mark_body, marks):
    assert answered(post("/answers", mark_body())) == STORED
    assert answered(post("/answers", mark_body())) == STORED
    assert len(marks()) == 1


def test_another_persons_mark_once_one_is_kept_is_refused(record, exposed, post, mark_body, marks):
    other = Actor(ActorKind.PERSON_AT_THE_CLIENT, "another-login-made-up")
    record.add(MarkedRotated(work=exposed.work, stage=Stage.INTAKE, round=1, by=other, at=AT))

    assert answered(post("/answers", mark_body())) == refused("ANOTHER_MARK")
    assert [mark.by for mark in marks()] == [other]


def test_a_notice_the_record_doesnt_hold_is_refused(post, mark_body, marks):
    body = mark_body(exposure='exposed credential: ["client-made-up", "never reported"]')
    assert answered(post("/answers", body)) == refused("NO_EXPOSURE")
    assert marks() == []


@pytest.mark.parametrize(
    "changes",
    [{"answer": "approve"}, {"exposure": "work-made-up"}, {"exposure": 7}, {"reason": "done"}],
    ids=["another answer", "not a notice's name", "not text", "a field it doesn't take"],
)
def test_a_mark_that_isnt_whole_is_refused_and_records_nothing(post, mark_body, marks, changes):
    assert answered(post("/answers", mark_body(**changes))) == refused("NOT_AN_ANSWER")
    assert marks() == []
