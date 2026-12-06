"""Rule 21, the add-an-acceptance path's part: an acceptance sent again is stored and adds nothing,
before the conveyor steps and after (D-132)."""

from datetime import timedelta

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, NotAccepted
from sds.orchestrator.stages import Stage
from sds.release.add_an_acceptance import Acceptance
from tests.orchestrator.not_accepted.conftest import REASON


def test_rule_21_the_same_acceptance_twice_is_stored_once(waiting, accept):
    assert accept() == STORED
    kept = list(waiting.record.kept)
    assert accept() == STORED
    assert waiting.record.kept == kept
    assert len(waiting.of(Accepted)) == 1


def test_rule_21_the_same_not_accepting_twice_is_stored_once(waiting, accept):
    assert accept(answer=Acceptance.NOT_ACCEPT, reason=REASON) == STORED
    kept = list(waiting.record.kept)
    assert accept(answer=Acceptance.NOT_ACCEPT, reason=REASON) == STORED
    assert waiting.record.kept == kept


def test_rule_21_the_same_acceptance_sent_later_is_the_same(waiting, accept):
    """`at` isn't what an answer is: a resend at a later time is the same answer."""
    assert accept() == STORED
    assert accept(at=waiting.now + timedelta(hours=1)) == STORED
    assert len(waiting.of(Accepted)) == 1


def test_rule_21_the_same_acceptance_after_the_work_moved_to_release_is_stored(waiting, accept):
    assert accept() == STORED
    waiting.step()
    assert waiting.visits()[-1] == (Stage.RELEASE, 1)
    kept = list(waiting.record.kept)
    assert accept() == STORED
    assert waiting.record.kept == kept


def test_rule_21_the_same_not_accepting_after_the_work_ended_is_stored(waiting, accept):
    assert accept(answer=Acceptance.NOT_ACCEPT, reason=REASON) == STORED
    assert waiting.run().kind is StepKind.FINISHED
    kept = list(waiting.record.kept)
    assert accept(answer=Acceptance.NOT_ACCEPT, reason=REASON) == STORED
    assert waiting.record.kept == kept
    assert len(waiting.of(NotAccepted)) == 1
