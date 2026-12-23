"""Rule 21, the npm reporter's part: a report run again does no harm. The same fact reported again
finds the work it started, and starts no other. Whether Update is on that can't be read is
reported, never taken as off."""

from sds.intake.answers import Taken
from sds.members_and_directives.feature_in_force import FeatureInForce, FeatureIs
from sds.orchestrator.entries import Happened
from tests.intake.npm.conftest import EVERY, NAMED, NOW


def test_rule_21_the_same_fact_reported_again_starts_its_work_once(reporter, registry, works):
    registry.versions["left-pad"] = "1.4.0"
    [first] = reporter.report(NOW)
    [again] = reporter.report(NOW + EVERY)
    assert again.answer.taken is Taken.STORED
    assert again.answer.work == first.answer.work
    assert [type(entry) for entry in works.kept] == [Happened]


def test_rule_21_whether_update_is_on_that_couldnt_be_checked_is_reported_and_reads_nothing(
    reporter, dependencies, registry, works
):
    dependencies.is_update = FeatureInForce(FeatureIs.COULDNT_CHECK, "made-up reason")
    [report] = reporter.report(NOW)
    assert (report.member, report.answer.taken) == (NAMED, Taken.COULDNT_CHECK)
    assert "Update" in report.answer.reason and "made-up reason" in report.answer.reason
    assert (dependencies.read, registry.asked, works.kept) == ([], [], [])
    assert reporter.looked == {None}
