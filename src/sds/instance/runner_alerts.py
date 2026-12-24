"""The alerts the instance's runner raises: a closed set, each title fixed words declared once here
(build quality 1), with its severity, and the one way the runner sends one.

A title never names a work, a member, or an error; the message does, and an error only by its type,
since its text can hold a secret (Code Brain 5). Each alert's key is `alert_keys`'s, the same for
the same condition, so alert-hub counts one sent again as a repeat (rule 21). Each telling of an
exposed credential is an alert of its own.
"""

from enum import Enum
from typing import Final

import structlog

from sds.identity_and_secrets.inventory import WARDENS_SECRETS
from sds.instance.alarm import SendsAlerts
from sds.instance.alert_keys import path_key, telling_key
from sds.intake.answers import Taken
from sds.intake.exposure_lane import ExposureReport
from sds.modules.alert_hub.alert import FIRING, RESOLVED, Alert
from sds.modules.alert_hub.answers import Send

LOG = structlog.get_logger(__name__)

CRITICAL: Final = "critical"
WARNING: Final = "warning"


class RunnerAlert(Enum):
    LOCK_NOT_TAKEN = "An instance's runner can't take the record's lock"
    PASS_RAISED = "An instance's pass raised"
    REPORTER_RAISED = "An instance's reporter raised"
    STOP_UNREADABLE = "The Warden's stop is missing or can't be read"
    ALARM_COULDNT_CHECK = "An instance's work alarm couldn't check a work"
    READ_FAILED = "An instance couldn't read a work"
    STEP_RAISED = "An instance's step raised"
    REPORT_COULDNT_CHECK = "A report couldn't check"
    REPORT_REFUSED = "A report was refused"
    KNOWN_VULNERABILITY = "A member's dependency has a known vulnerability"
    APP_DOWN = "A member's app is down"
    RESTARTS_PAST_THE_LIMIT = "An app's restarts are past their limit"
    BACKUP_MISSED = "A member's last good backup is older than a night"
    RECORD_BACKUP_MISSED = "The last good backup of an instance's own record is older than a night"
    EXPOSED_CREDENTIAL = "A credential SDS can't rotate is exposed"
    EXPOSED_AND_ROTATING = "A secret SDS rotates is exposed"
    CREDENTIAL_NOT_KNOWN_TO_WORK = "Change Manager's credential isn't known to work"
    CLIENTS_SECRET_PAST_ITS_AGE = "A client's own secret is past its rotation age"
    SECRET_PAST_ITS_AGE = "A secret SDS makes for itself is past its rotation age"
    WARDENS_SECRET_PAST_ITS_AGE = "A secret only the Warden can rotate is past its rotation age"

    @property
    def title(self) -> str:
        return self.value

    @property
    def severity(self) -> str:
        return WARNING if self in _WARNINGS else CRITICAL


# A report that wasn't stored, by how Intake took it.
_ABOUT_A_REPORT: Final = {
    Taken.COULDNT_CHECK: RunnerAlert.REPORT_COULDNT_CHECK,
    Taken.REFUSED: RunnerAlert.REPORT_REFUSED,
}

# SDS rotates a secret past its age that it makes itself.
_WARNINGS: Final = frozenset(
    {
        *_ABOUT_A_REPORT.values(),
        RunnerAlert.KNOWN_VULNERABILITY,
        RunnerAlert.SECRET_PAST_ITS_AGE,
    }
)


def report_alert(taken: Taken) -> RunnerAlert:
    """The alert for a report Intake didn't store. Stored raises `KeyError`: it's no alert."""
    return _ABOUT_A_REPORT[taken]


def send_alert(
    sender: SendsAlerts, key: str, alert: RunnerAlert, message: str, status: str = FIRING
) -> bool:
    """Send `alert`, firing unless `status` says resolved, with `message`, log a send that failed,
    and say if it was sent."""
    sending = Alert(
        key=key, severity=alert.severity, status=status, title=alert.title, message=message
    )
    try:
        sent = sender.send(sending)
    except Exception as error:
        # Not swallowed: logged by the error's type; there's no other way left to raise it.
        LOG.error("an alert couldn't be sent", key=key, error=type(error).__name__)
        return False
    if sent.answer is Send.SENT:
        return True
    LOG.error("an alert couldn't be sent", key=key, reason=sent.reason)
    return False


def path_check(instance: str) -> Alert:
    """What checks the path to alert-hub without raising anything: resolved, on a key that never
    fires, which alert-hub ignores."""
    return Alert(
        key=path_key(instance),
        severity=WARNING,
        status=RESOLVED,
        title="An instance checks its path to alert-hub",
        message="Nothing is wrong: this only checks that an alert would arrive.",
    )


def raise_exposure(sender: SendsAlerts, instance: str, report: ExposureReport) -> bool:
    """Raise a telling of an exposed credential to the Warden, keyed by its notice and its number,
    naming the secret by the store's name, and say whether it was sent."""
    if report.number is None:
        raise ValueError("a notice that couldn't check is no telling")
    whose = "of the client" if report.member is None else f"of the client's member {report.member}"
    cant = "SDS can't rotate it"
    if report.secret in WARDENS_SECRETS:
        whose, cant = "of the client's instance of SDS", "only the Warden can rotate it"
    message = (
        f"The credential {report.secret}, {whose}, is exposed, and {cant}."
        f" Raised {report.number} times until the client marks it rotated in Change Manager."
    )
    key = telling_key(instance, report.work, report.number)
    sent = send_alert(sender, key, RunnerAlert.EXPOSED_CREDENTIAL, message)
    if sent:
        LOG.info("an alert was sent", key=key)
    return sent
