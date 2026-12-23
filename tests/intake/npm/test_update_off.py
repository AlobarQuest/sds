"""The npm reporter while Update is off for a member: it reads nothing of the member's, and reports
nothing, until Update is on again."""

from sds.members_and_directives.feature_in_force import FeatureInForce, FeatureIs
from sds.modules.npm_registry.advisories import Vulnerability, Vulnerable
from tests.intake.npm.conftest import NAMED, NOW


def test_with_update_off_no_dependency_is_read_or_reported(
    reporter, dependencies, registry, member_record, works
):
    registry.versions["left-pad"] = "1.4.0"
    registry.vulnerabilities["left-pad"] = Vulnerability(
        Vulnerable.VULNERABLE, advisories=("GHSA-a",), vulnerable="<1.4.0", fixed="1.4.0"
    )
    dependencies.is_update = FeatureInForce(FeatureIs.OFF)
    assert reporter.report(NOW) == ()
    assert (dependencies.read, registry.asked) == ([], [])
    assert member_record.kept == works.kept == []
    # It looked at the member whole, so an alert raised while Update was on closes.
    assert reporter.looked == {None, NAMED}

    dependencies.is_update = FeatureInForce(FeatureIs.ON)
    assert len(reporter.report(NOW)) == 2
