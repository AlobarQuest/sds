"""A known vulnerability SDS starts no work for is told to the Warden: one warning for each member,
dependency, and version."""

from sds.instance.alert_keys import not_stored_key, report_key, vulnerability_key
from sds.instance.runner_alerts import RunnerAlert
from sds.intake.answers import Taken
from sds.record.member_entries import MemberName
from tests.instance.run.alerts.conftest import titled
from tests.instance.run.known_vulnerabilities.conftest import EVERY, vulnerable
from tests.intake.npm.conftest import MEMBER as THE_MEMBER

MEMBER = MemberName.of(THE_MEMBER)
TITLE = RunnerAlert.KNOWN_VULNERABILITY.title


def test_a_nested_one_is_a_warning_that_names_the_member_dependency_version_and_seriousness(
    looks, passes, hub, npm, dependencies, record
):
    dependencies.nested = [("deep", "0.1.0"), ("deep", "0.2.0")]
    npm.found = {"deep": vulnerable()}
    passes(looks).run()
    alerts = titled(hub, TITLE)
    assert {alert["severity"] for alert in alerts} == {"warning"}
    assert len({alert["key"] for alert in alerts}) == 2
    for alert, version in zip(alerts, ("0.1.0", "0.2.0"), strict=True):
        for told in (MEMBER.name, f"deep {version}", "high"):
            assert told in alert["message"]
    assert record.kept == []


def test_an_unknown_seriousness_is_still_told(looks, passes, hub, npm, dependencies):
    dependencies.nested = [("deep", "0.1.0")]
    npm.found = {"deep": vulnerable("zz-made-up")}
    passes(looks).run()
    [alert] = titled(hub, TITLE)
    assert "unknown" in alert["message"]
    assert "zz-made-up" not in alert["message"]


def test_a_direct_one_with_a_fix_starts_its_work_once_and_isnt_told(
    looks, passes, clock, hub, npm, record
):
    npm.found = {"left-pad": [{"id": 7, "vulnerable_versions": "<1.3.1", "severity": "high"}]}
    npm.published = {"left-pad": ["1.3.0", "1.3.1"]}
    loop = passes(looks)
    loop.run()
    clock.later(EVERY)
    loop.run()
    assert len(record.works()) == 1
    assert titled(hub, TITLE) == []


def test_a_direct_one_with_no_fix_reaches_the_warden_as_its_works_stop(
    looks, passes, hub, npm, record
):
    npm.found = {"left-pad": vulnerable()}
    npm.published = {"left-pad": ["1.3.0"]}
    passes(looks).run(3)
    [work] = record.works()
    told = [alert for alert in hub.sent if work in alert["title"] + alert["message"]]
    assert [alert["severity"] for alert in told] == ["critical"]


def test_a_key_can_never_be_a_reports():
    key = vulnerability_key("sds-a", MEMBER, "deep", "0.1.0")
    reports = [report_key("sds-a", MEMBER, "deep"), report_key("sds-a", None, None)]
    assert key.split(":")[:2] == reports[0].split(":")[:2]
    assert all(key.split(":")[2] != report.split(":")[2] for report in reports)
    assert key not in [not_stored_key(report, Taken.REFUSED) for report in reports]
