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
rotation waits until the stop is cleared, and until another rotation of the same secret has ended,
and then goes on by itself. The command says which it waits for.

It ends in one JSON log line on stdout, which says which response is open and by which work, or why
there's none. It exits 0 for a response that's open, also when it waits, 2 for a report that's
refused, and 3 when it couldn't check: run it again, which finds the response if it was started.

A value may have been given anywhere on the command line. So a command line that isn't in its form
is refused in fixed words, which never repeat any of it, and an error is named by its type alone.
"""

import argparse
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, NoReturn

import structlog

from sds.instance.instance_secrets import client_of, sdk_for
from sds.instance.json_logs import configure_logging
from sds.instance.onboard_member import instances_outbound
from sds.instance.outside import outside_parts
from sds.instance.places import BITWARDEN_TOKEN_FILE, LANDLORD_CREDENTIAL_FILE, WARDENS_STOP_FILE
from sds.instance.run_settings import INSTANCE_NAME
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import Outside
from sds.intake.answers import Taken
from sds.intake.exposure_report import COMMAND, ExposureReported, Response, report_an_exposure
from sds.orchestrator.beside_a_rotation import why_a_rotation_waits
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, read_stop

LOG = structlog.get_logger(__name__)

OPEN: Final = 0
REFUSED: Final = 2
COULDNT_CHECK: Final = 3
WAITS: Final = "the Warden's stop isn't clear, so the rotation waits until it is"
NOT_KNOWN: Final = "whether the rotation waits for another couldn't be read"
NOT_IN_FORM: Final = (
    "the command line isn't in its form: --settings, --secret, and --by, and --member if the secret"
    " is for one; nothing given is repeated here, since it may hold a value"
)


class BadArgumentsError(Exception):
    """The command line isn't in its form. It holds none of it."""


class QuietParser(argparse.ArgumentParser):
    """Raises on a command line that isn't in its form, and prints none of it."""

    def error(self, message: str) -> NoReturn:
        """`message` repeats what was given, so it goes nowhere."""
        raise BadArgumentsError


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
    parser = QuietParser(
        prog=COMMAND, description="Report that a secret is exposed.", allow_abbrev=False
    )
    parser.add_argument("--settings", type=Path, required=True, help="the instance's settings")
    parser.add_argument("--secret", required=True, help="the secret's name, never its value")
    parser.add_argument("--member", help="the client's member the secret is for, if any")
    parser.add_argument("--by", required=True, help="the name of the Warden running it")
    configure_logging()
    try:
        arguments = parser.parse_args(argv)
    except BadArgumentsError:
        # Not swallowed: the report is refused, in words that repeat nothing given.
        LOG.error("the report is refused", reason=NOT_IN_FORM)
        return REFUSED
    try:
        settings = read_the_instances_settings(arguments.settings)
    except SettingsRefusedError as refusal:
        LOG.error("the report is refused: the settings", problems=list(refusal.problems))
        return REFUSED
    configure_logging(settings.value_of(INSTANCE_NAME))
    client = client_of(settings)
    report = ExposureReported(
        client=client.name,
        secret=arguments.secret,
        member=arguments.member,
        by=arguments.by,
        at=now(),
    )
    try:
        outside = parts_of(settings)
        with outside.rotation_turn():
            reported = report_an_exposure(outside.record, client, outside.members, report)
    except Exception as error:
        # Not swallowed: said as couldn't check, by the error's type, since its text can hold a part
        # of the record's address, or of what was given.
        LOG.error("the report couldn't be checked", reason=type(error).__name__)
        return COULDNT_CHECK
    answer = reported.answer
    if answer.taken is not Taken.STORED or reported.response is None:
        refused = answer.taken is Taken.REFUSED
        said = "the report is refused" if refused else "the report couldn't be checked"
        LOG.error(said, reason=answer.reason)
        return REFUSED if refused else COULDNT_CHECK
    more = {}
    if reported.response is Response.ROTATION and (waits := _waits(outside, answer.work)):
        more["waits"] = waits
    LOG.info(
        "the exposure is reported",
        secret=report.secret,
        response=reported.response.value,
        work=answer.work,
        by=report.by,
        **more,
    )
    return OPEN


def _waits(outside: Outside, work: str | None) -> str:
    """What the rotation waits for: the Warden's stop, another rotation of its secret, or both.
    Empty: nothing."""
    held = read_stop(outside.stop, Stage.INTAKE).switch is not Switch.CLEAR
    try:
        assert work is not None
        beside = why_a_rotation_waits(work, outside.record.entries(work), outside.record)
    except Exception as error:
        # Not swallowed: the exposure is recorded, which the command says, beside this.
        LOG.error("what the rotation waits for couldn't be read", error=type(error).__name__)
        beside = NOT_KNOWN
    return "; ".join(why for why in (WAITS if held else None, beside) if why)
