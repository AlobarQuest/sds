"""Rule 25, the npm reporter's part: only a fact about a dependency the member names itself starts
work, so nothing changes what no piece of work names."""

from sds.intake.npm_reports import KnownVulnerability
from sds.modules.npm_registry.advisories import Vulnerability
from tests.intake.npm.conftest import NAMED, NOW


def test_rule_25_a_dependency_the_member_doesnt_name_starts_no_work_whatever_fixes_it(
    reporter, dependencies, registry, works, member_record
):
    dependencies.nested = [("deep", "0.1.0")]
    registry.vulnerabilities["deep"] = Vulnerability.of(("7",), "*", "critical")
    registry.fixes["deep"] = "0.2.0"
    [told] = reporter.report(NOW)
    assert type(told) is KnownVulnerability
    assert works.kept == []
    assert [entry.kind for entry in member_record.entries(NAMED)] == [None]
