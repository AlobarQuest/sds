"""Rule 28, the add-an-acceptance path's part: the record is only added to. A second, different
answer for a round is refused before it's added; one that loses a race is kept, has no effect, and
is refused (D-132)."""

import pytest

from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.accepting import CantAccept
from sds.orchestrator.entries import Accepted, NotAccepted, Stopped
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.release.add_an_acceptance import Acceptance
from tests.decide.conftest import WHO_ANSWERED
from tests.release.acceptance.conftest import Spy, is_cant_accept

OTHER_REASON = "another reason, zq-other-2210"


def answers(flow):
    return flow.of(Accepted) + flow.of(NotAccepted)


def not_accepted(flow, reason=OTHER_REASON):
    return NotAccepted(
        work=flow.work, stage=Stage.RELEASE, round=1, by=WHO_ANSWERED, at=flow.now, reason=reason
    )


def accepted(flow):
    return Accepted(work=flow.work, stage=Stage.RELEASE, round=1, by=WHO_ANSWERED, at=flow.now)


@pytest.mark.parametrize(
    ("first", "then"),
    [
        ({}, {"answer": Acceptance.NOT_ACCEPT}),
        ({"answer": Acceptance.NOT_ACCEPT}, {}),
        ({"answer": Acceptance.NOT_ACCEPT, "reason": "one"}, {"answer": Acceptance.NOT_ACCEPT}),
        ({"answer": Acceptance.NOT_ACCEPT}, {"answer": Acceptance.NOT_ACCEPT, "reason": "two"}),
        (
            {"answer": Acceptance.NOT_ACCEPT, "reason": "one"},
            {"answer": Acceptance.NOT_ACCEPT, "reason": "two"},
        ),
    ],
    ids=["accept then not", "not then accept", "a reason then none", "none then one", "two"],
)
def test_rule_28_another_answer_for_the_round_is_refused_and_adds_nothing(
    waiting, accept, first, then
):
    assert accept(**first) == STORED
    kept = list(waiting.record.kept)
    found = accept(**then)
    is_cant_accept(found, CantAccept.ANSWERED)
    assert waiting.record.kept == kept


def test_rule_28_the_opposite_answer_added_first_wins_and_the_loser_is_kept(waiting, accept):
    """Another answer is added between the path's read and its add. Both are kept, the first stands,
    and the loser has no effect."""
    first = not_accepted(waiting)
    spy = Spy(waiting.record, first=lambda: waiting.record.add(first))
    is_cant_accept(accept(record=spy), CantAccept.ANSWERED)
    assert answers(waiting) == [accepted(waiting), first]
    place = where_it_stands(waiting.work, waiting.record.entries(waiting.work))
    assert place is not None
    assert place.not_accepted == first
    assert not place.accepted


def test_rule_28_the_same_kind_with_another_reason_added_first_is_read_again(waiting, accept):
    """The record refuses the add with a conflict, and the path reads again to answer."""
    first = not_accepted(waiting)
    spy = Spy(waiting.record, first=lambda: waiting.record.add(first))
    found = accept(record=spy, answer=Acceptance.NOT_ACCEPT, reason="mine")
    is_cant_accept(found, CantAccept.ANSWERED)
    assert spy.calls == ["entries", "add", "entries"]
    assert answers(waiting) == [first]


def test_rule_28_the_same_answer_added_first_is_stored(waiting, accept):
    spy = Spy(waiting.record, first=lambda: waiting.record.add(accepted(waiting)))
    assert accept(record=spy) == STORED
    assert answers(waiting) == [accepted(waiting)]


def test_rule_28_an_acceptance_that_loses_the_race_to_a_stop_is_kept_with_no_effect(
    waiting, accept
):
    stopped = Stopped(
        work=waiting.work,
        stage=Stage.VERIFY,
        round=1,
        by=waiting.instance,
        at=waiting.now,
        reason="a stop",
    )
    found = accept(record=Spy(waiting.record, first=lambda: waiting.record.add(stopped)))
    is_cant_accept(found, CantAccept.STOPPED)
    entries = waiting.record.entries(waiting.work)
    [kept] = waiting.of(Accepted)
    assert entries.index(kept) > entries.index(stopped)


def test_rule_28_a_record_that_doesnt_hold_the_acceptance_after_adding_it_is_couldnt_check(
    waiting, accept
):
    class Drops(Spy):
        def add(self, entry):
            self.calls.append("add")

    found = accept(record=Drops(waiting.record))
    assert found.taken is Taken.COULDNT_CHECK
    assert "doesn't hold" in found.reason
    assert answers(waiting) == []


def test_rule_28_the_refusal_is_never_another_answer_s(waiting, accept):
    accept()
    assert accept(answer=Acceptance.NOT_ACCEPT).refusal is Refusal.CANT_ACCEPT
