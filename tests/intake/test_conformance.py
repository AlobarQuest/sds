"""The door's conformance check: on the door, on both records, and on doors that break one part."""

from dataclasses import replace
from typing import Any

import pytest

from sds.checks.result import Answer
from sds.intake.answers import STORED, IntakeAnswer, Refusal, Taken, refused, started
from sds.intake.conformance import check_something_happened
from sds.intake.something_happened import facts_work, something_happened
from sds.members_and_directives.coverage import Unread
from sds.record.member_entries import Reported
from sds.record.samples import MODULE
from tests.orchestrator.conftest import InMemoryRecord


def test_the_door_meets_its_contract_in_memory(in_memory, work_record, client):
    result = check_something_happened(something_happened, in_memory, work_record, client)
    assert result.answer is Answer.PASSED, result.reason


def test_the_door_meets_its_contract_on_postgresql(postgres, postgres_work_record, client):
    result = check_something_happened(something_happened, postgres, postgres_work_record, client)
    assert result.answer is Answer.PASSED, result.reason


def _refuses_a_repeat(record, works, members, facts, changes, reported):
    if record.entries(reported.member):
        return refused(Refusal.A_CONFLICT)
    return something_happened(record, works, members, facts, changes, reported)


def _stores_when_unread(record, works, members, facts, changes, reported):
    if isinstance(members, Unread) or members is None:
        record.add(Reported(**vars(reported)))
        return STORED
    return something_happened(record, works, members, facts, changes, reported)


def _stores_for_any_member(record, works, members, facts, changes, reported):
    answer = something_happened(record, works, members, facts, changes, reported)
    if answer.refusal is Refusal.NOT_A_MEMBER:
        record.add(Reported(**vars(reported)))
        return STORED
    return answer


def _repeats_the_secret(record, works, members, facts, changes, reported):
    answer = something_happened(record, works, members, facts, changes, reported)
    if answer.refusal is Refusal.A_SECRET:
        return replace(answer, reason=f"{answer.reason}: {reported!r}")
    return answer


def _lets_a_blank_name_through(record, works, members, facts, changes, reported):
    if getattr(reported, "fact", None) == " ":
        return STORED
    return something_happened(record, works, members, facts, changes, reported)


def _stores_when_the_record_fails(record, works, members, facts, changes, reported):
    answer = something_happened(record, works, members, facts, changes, reported)
    return STORED if answer.taken is Taken.COULDNT_CHECK else answer


def _gives_a_conflict_as_another_refusal(record, works, members, facts, changes, reported):
    answer = something_happened(record, works, members, facts, changes, reported)
    if answer.refusal is Refusal.A_CONFLICT:
        return refused(Refusal.CANT_BE_KEPT)
    return answer


def _starts_no_work(record, works, members, facts, changes, reported):
    answer = something_happened(record, InMemoryRecord(), members, facts, changes, reported)
    return STORED if answer.taken is Taken.STORED else answer


def _starts_work_for_none(record, works, members, facts, changes, reported):
    answer = something_happened(record, works, members, facts, changes, reported)
    if (
        answer.taken is Taken.STORED
        and answer.work is None
        and getattr(reported, "kind", None) is not None
    ):
        return started("a work")
    return answer


def _takes_cant_tell_as_none(record, works, members, facts, changes, reported):
    answer = something_happened(record, works, members, facts, changes, reported)
    if answer.taken is Taken.COULDNT_CHECK and getattr(reported, "kind", None) is not None:
        record.add(Reported(**vars(reported)))
        return STORED
    return answer


def _says_started_when_the_add_failed(record, works, members, facts, changes, reported):
    answer = something_happened(record, works, members, facts, changes, reported)
    if answer.taken is Taken.COULDNT_CHECK and getattr(reported, "kind", None) is not None:
        return started(facts_work(reported.member, reported.fact))
    return answer


def _takes_a_kind_from_anyone(record, works, members, facts, changes, reported):
    if getattr(reported, "kind", None) is not None:
        reported = replace(reported, by=MODULE)
    return something_happened(record, works, members, facts, changes, reported)


def _takes_any_values(record, works, members, facts, changes, reported):
    answer = something_happened(record, works, members, facts, changes, reported)
    if answer.refusal in (Refusal.NOT_A_KIND, Refusal.NOT_ITS_VALUES):
        return STORED
    return answer


def _gives_something_else(record, works, members, facts, changes, reported):
    something_happened(record, works, members, facts, changes, reported)
    return "stored"


def _raises(record, works, members, facts, changes, reported):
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
        (_starts_no_work, Answer.FAILED),
        (_starts_work_for_none, Answer.FAILED),
        (_takes_cant_tell_as_none, Answer.FAILED),
        (_says_started_when_the_add_failed, Answer.FAILED),
        (_takes_a_kind_from_anyone, Answer.FAILED),
        (_takes_any_values, Answer.FAILED),
        (_gives_something_else, Answer.FAILED),
        (_raises, Answer.COULDNT_CHECK),
    ],
    ids=lambda value: getattr(value, "__name__", "").strip("_") or None,
)
def test_a_door_that_breaks_one_part_doesnt_pass(in_memory, work_record, client, door, answer):
    assert check_something_happened(door, in_memory, work_record, client).answer is answer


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


def test_only_stored_names_a_work_by_its_name():
    assert started("work-1").work == "work-1"
    assert STORED.work is None
    for wrong in (
        {"taken": Taken.STORED, "work": " "},
        {"taken": Taken.STORED, "work": 7},
        {"taken": Taken.COULDNT_CHECK, "reason": "a reason", "work": "work-1"},
        {"taken": Taken.REFUSED, "refusal": Refusal.A_SECRET, "reason": "r", "work": "work-1"},
    ):
        with pytest.raises(ValueError, match="only stored names a work"):
            IntakeAnswer(**wrong)
