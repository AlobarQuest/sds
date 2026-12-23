"""The runner's alerts for house rule 5's lane: a backup reported is logged, and a missed night,
couldn't check, and a refusal are each an alert keyed by the member, whose message names the
member and never an error's text."""

from dataclasses import replace
from datetime import UTC, datetime

from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.intake.answers import Refusal, couldnt_check, refused, started
from sds.intake.backup_lane import BackupMissed, BackupReport
from sds.record.member_entries import MemberName
from tests.instance.run.conftest import named
from tests.intake.npm.conftest import MEMBER as THE_MEMBER

MEMBER = MemberName.of(THE_MEMBER)
SINCE = datetime(2026, 12, 13, 2, tzinfo=UTC)


class Fixed:
    def __init__(self, *reports):
        self.reports = reports

    def report(self, now):
        return self.reports


def sent_for(wired, clock, hub, *reports):
    Runner(replace(wired, reporters=named(Fixed(*reports))), clock).one_pass()
    return [alert for alert in hub.sent if alert["title"] in {a.title for a in RunnerAlert}]


def test_a_backup_reported_is_no_alert(wired, clock, hub):
    assert sent_for(wired, clock, hub, BackupReport(MEMBER, started("work-1"))) == []


def test_a_missed_night_is_a_critical_alert_naming_the_member_and_its_last_good_backup(
    wired, clock, hub
):
    [alert] = sent_for(wired, clock, hub, BackupMissed(MEMBER, SINCE))

    assert alert["title"] == RunnerAlert.BACKUP_MISSED.title
    assert alert["severity"] == "critical"
    assert MEMBER.name in alert["message"]
    assert SINCE.isoformat() in alert["message"]


def test_couldnt_check_and_a_refusal_are_alerts_and_neither_hides_the_other(wired, clock, hub):
    unsure, refusal, missed = sent_for(
        wired,
        clock,
        hub,
        BackupReport(MEMBER, couldnt_check("its footprint's databases couldn't be checked")),
        BackupReport(MEMBER, refused(Refusal.NOT_A_MEMBER)),
        BackupMissed(MEMBER, SINCE),
    )

    assert unsure["title"] == RunnerAlert.REPORT_COULDNT_CHECK.title
    assert refusal["title"] == RunnerAlert.REPORT_REFUSED.title
    assert len({unsure["key"], refusal["key"], missed["key"]}) == 3


def test_the_client_s_members_unread_is_an_alert_for_the_client(wired, clock, hub):
    [alert] = sent_for(wired, clock, hub, BackupReport(None, couldnt_check("unread")))

    assert "the client's members" in alert["message"]
