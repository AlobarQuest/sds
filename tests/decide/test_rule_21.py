"""Rule 21, an answer's part: the same answer sent again is stored, and adds nothing, so a retry is
safe. It stays stored after the work moves on. The same holds at the door "something happened", once
Decide has asked the client."""

from sds.intake.answers import STORED
from sds.orchestrator.entries import Answer, Answered
from sds.orchestrator.stages import Stage


def test_rule_21_the_same_answer_again_is_stored_with_no_second_entry(at_decide, answer, arrival):
    sent = arrival(answer=Answer.REFUSE, reason="not this month")
    assert answer(sent) == STORED
    before = list(at_decide.record.kept)
    assert answer(sent) == STORED
    assert at_decide.record.kept == before


def test_rule_21_the_same_answer_later_with_another_time_adds_nothing(at_decide, answer, arrival):
    assert answer() == STORED
    later = arrival(at=at_decide.now.replace(hour=9))
    assert answer(later) == STORED
    assert len(at_decide.of(Answered)) == 1


def test_rule_21_the_same_answer_again_after_the_work_moved_on_is_stored(at_decide, answer):
    assert answer() == STORED
    at_decide.run_to(Stage.MAKE)
    before = list(at_decide.record.kept)
    assert answer() == STORED
    assert at_decide.record.kept == before


def test_rule_21_at_the_door_something_happened_the_same_answer_again_adds_nothing(asked, answer):
    assert answer() == STORED
    before = list(asked.record.kept)
    assert answer() == STORED
    assert asked.record.kept == before
