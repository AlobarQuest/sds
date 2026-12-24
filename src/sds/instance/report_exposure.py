"""`main`, the console script `sds-report-exposure`: the Warden reports that a secret is exposed
(house rule 1; rules 11, 21, 23, 24, 30, and 35). Run it in the instance's container, as the
instance's user, with the instance's settings:

    sds-report-exposure --settings /etc/sds/settings.toml --secret <name> --by "<the Warden's name>"

`--secret` is the secret's name in the secret inventory, never its value: a name that isn't there is
refused, and isn't repeated. `--member` names the client's member a client's own secret is for. What
happens next is picked from the inventory (`sds.intake.exposure_report`): SDS rotates the secret, or
tells the Warden and the client until it's marked rotated. `docs/operations/exposed-secret.md` says
which, for each secret. Run again while that's open, it finds it and starts nothing more.

The report is taken whatever the Warden's stop says: it's an entry, and the instance tells of it. A
rotation waits until the stop is cleared, and the command says so.

It ends in one JSON log line on stdout, which says which response is open and by which work, or why
there's none. It exits 0 for a response that's open, 2 for a report that's refused, and 3 when it
couldn't check, which reports nothing: run it again.
"""

import argparse
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import structlog
from sqlalchemy.exc import SQLAlchemyError

from sds.instance.instance_secrets import sdk_for
from sds.instance.json_logs import configure_logging
from sds.instance.onboard_member import instances_outbound
from sds.instance.outside import outside_parts
from sds.instance.outside_settings import CLIENT_NAME
from sds.instance.places import BITWARDEN_TOKEN_FILE, LANDLORD_CREDENTIAL_FILE, WARDENS_STOP_FILE
from sds.instance.run_settings import INSTANCE_NAME
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import Outside
from sds.intake.answers import Taken
from sds.intake.exposure_report import COMMAND, ExposureReported, Response, report_an_exposure
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, read_stop

LOG = structlog.get_logger(__name__)

OPEN: Final = 0
REFUSED: Final = 2
COULDNT_CHECK: Final = 3
WAITS: Final = "the Warden's stop isn't clear, so the rotation waits until it is"


def the_instances_parts(settings: Settings) -> Outside:
    """The instance's outside parts, as its own commands build them. Building them reaches
    nothing."""
    return outside_parts(
        settings,
        token_file=BITWARDEN_TOKEN_FILE,
        sdk=sdk_for(settings),
        outbound=instances_outbound(settings),
        stop_file=WARDENS_STOP_FILE,
        landlord_credential_file=LANDLORD_CREDENTIAL_FILE,
    )


def main(
    argv: Sequence[str] | None = None,
    *,
    parts_of: Callable[[Settings], Outside] = the_instances_parts,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    parser = argparse.ArgumentParser(prog=COMMAND, description="Report that a secret is exposed.")
    parser.add_argument("--settings", type=Path, required=True, help="the instance's settings")
    parser.add_argument("--secret", required=True, help="the secret's name, never its value")
    parser.add_argument("--member", help="the client's member the secret is for, if any")
    parser.add_argument("--by", required=True, help="the name of the Warden running it")
    arguments = parser.parse_args(argv)
    configure_logging()
    try:
        settings = read_the_instances_settings(arguments.settings)
    except SettingsRefusedError as refusal:
        LOG.error("the report is refused: the settings", problems=list(refusal.problems))
        return REFUSED
    configure_logging(settings.value_of(INSTANCE_NAME))
    outside = parts_of(settings)
    report = ExposureReported(
        client=settings.value_of(CLIENT_NAME),
        secret=arguments.secret,
        member=arguments.member,
        by=arguments.by,
        at=now(),
    )
    try:
        with outside.rotation_turn():
            reported = report_an_exposure(outside.record, outside.members, report)
    except SQLAlchemyError as error:
        # Not swallowed: said as couldn't check, by the error's type, since its text can hold a part
        # of the record's address.
        LOG.error("the report couldn't be checked", reason=type(error).__name__)
        return COULDNT_CHECK
    answer = reported.answer
    if answer.taken is not Taken.STORED or reported.response is None:
        refused = answer.taken is Taken.REFUSED
        said = "the report is refused" if refused else "the report couldn't be checked"
        LOG.error(said, reason=answer.reason)
        return REFUSED if refused else COULDNT_CHECK
    more = {}
    if reported.response is Response.ROTATION:
        if read_stop(outside.stop, Stage.INTAKE).switch is not Switch.CLEAR:
            more["waits"] = WAITS
    LOG.info(
        "the exposure is reported",
        secret=report.secret,
        response=reported.response.value,
        work=answer.work,
        by=report.by,
        **more,
    )
    return OPEN
