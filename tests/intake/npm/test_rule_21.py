"""Rule 21, the npm reporter's part: a report run again does no harm. The same fact reported again
finds the work it started, and starts no other."""

from sds.intake.answers import Taken
from sds.orchestrator.entries import Happened
from tests.intake.npm.conftest import EVERY, NOW


def test_rule_21_the_same_fact_reported_again_starts_its_work_once(reporter, registry, works):
    registry.versions["left-pad"] = "1.4.0"
    [first] = reporter.report(NOW)
    [again] = reporter.report(NOW + EVERY)
    assert again.answer.taken is Taken.STORED
    assert again.answer.work == first.answer.work
    assert [type(entry) for entry in works.kept] == [Happened]
