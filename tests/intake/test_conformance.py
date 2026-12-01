"""The door's conformance check: on the door, on both records, and on doors that break one part."""

from dataclasses import replace
from typing import Any

import pytest

from sds.checks.result import Answer
from sds.intake.answers import STORED, IntakeAnswer, Refusal, Taken, refused
from sds.intake.conformance import check_something_happened
from sds.intake.something_happened import something_happened
from sds.members_and_directives.coverage import Unread
from sds.record.member_entries import Reported


def test_the_door_meets_its_contract_in_memory(in_memory, client):
    result = check_something_happened(something_happened, in_memory, client)
    assert result.answer is Answer.PASSED, result.reason


def test_the_door_meets_its_contract_on_postgresql(postgres, client):
    result = check_something_happened(something_happened, postgres, client)
    assert result.answer is Answer.PASSED, result.reason


def _refuses_a_repeat(record, members, reported):
    if record.entries(reported.member):
        return refused(Refusal.A_CONFLICT)
    return something_happened(record, members, reported)


def _stores_when_unread(record, members, reported):
    if isinstance(members, Unread) or members is None:
        record.add(Reported(**vars(reported)))
        return STORED
    return something_happened(record, members, reported)


def _stores_for_any_member(record, members, reported):
    answer = something_happened(record, members, reported)
    if answer.refusal is Refusal.NOT_A_MEMBER:
        record.add(Reported(**vars(reported)))
        return STORED
    return answer


def _repeats_the_secret(record, members, reported):
    answer = something_happened(record, members, reported)
    if answer.refusal is Refusal.A_SECRET:
        return replace(answer, reason=f"{answer.reason}: {reported!r}")
    return answer


def _lets_a_blank_name_through(record, members, reported):
    if getattr(reported, "fact", None) == " ":
        return STORED
    return something_happened(record, members, reported)


def _stores_when_the_record_fails(record, members, reported):
    answer = something_happened(record, members, reported)
    return STORED if answer.taken is Taken.COULDNT_CHECK else answer


def _gives_a_conflict_as_another_refusal(record, members, reported):
    answer = something_happened(record, members, reported)
    if answer.refusal is Refusal.A_CONFLICT:
        return refused(Refusal.CANT_BE_KEPT)
    return answer


def _gives_something_else(record, members, reported):
    something_happened(record, members, reported)
    return "stored"


def _raises(record, members, reported):
    raise RuntimeError("the door stopped")


@pytest.mark.parametrize(
    ("door", "answer"),
    [
        (_refuses_a_repeat, Answer.FAILED),
        (_stores_when_unread, Answer.FAILED),
        (_stores_for_any_member, Answer.FAILED),
        (_repeats_the_secret, Answer.FAILED),
        (_lets_a_blank_name_through, Answer.FAILED),
        (_stores_when_the_record_fails, Answer.FAILED),
        (_gives_a_conflict_as_another_refusal, Answer.FAILED),
        (_gives_something_else, Answer.FAILED),
        (_raises, Answer.COULDNT_CHECK),
    ],
    ids=lambda value: getattr(value, "__name__", "").strip("_") or None,
)
def test_a_door_that_breaks_one_part_doesnt_pass(in_memory, client, door, answer):
    assert check_something_happened(door, in_memory, client).answer is answer


def test_an_answer_says_one_of_three_and_cant_be_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(STORED)
    with pytest.raises(TypeError):
        bool(Taken.STORED)
    wrong_answers: list[dict[str, Any]] = [
        {"taken": Taken.STORED, "reason": "a reason"},
        {"taken": Taken.STORED, "refusal": Refusal.A_SECRET},
        {"taken": Taken.REFUSED, "reason": "a reason"},
        {"taken": Taken.REFUSED, "refusal": Refusal.A_SECRET},
        {"taken": Taken.COULDNT_CHECK},
        {"taken": Taken.COULDNT_CHECK, "refusal": Refusal.A_SECRET, "reason": "a reason"},
        {"taken": "stored"},
    ]
    for wrong in wrong_answers:
        with pytest.raises(ValueError):
            IntakeAnswer(**wrong)
