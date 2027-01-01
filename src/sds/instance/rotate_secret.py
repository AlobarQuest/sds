"""`main`, the console script `sds-rotate-secret`: the Warden asks for one secret's rotation, or
sees how one stands (house rule 2; rules 11, 12, 21, 23, 30, and 35). The server's own command runs
both, for each secret of each client (`deploy/server/rotate_every_client.py`), in the instance's
container, as the instance's user:

    sds-rotate-secret ask --settings /etc/sds/settings.toml --client <the client's name>
        --secret <name> --ask <the ask's name> --by "<the Warden's name>"
    sds-rotate-secret show --settings /etc/sds/settings.toml --client <the client's name>
        --work <the rotation's name>

Each names the client whose instance it's meant for. One whose settings name another client refuses
it before it reads its record or its stop (rule 12).

`ask` starts the rotation, or finds the one that answers the ask (`sds.intake.wardens_ask`), and
says how it stands. It asks for nothing while the Warden's stop isn't clear. `show` changes nothing.
Neither waits for the rotation: the instance does it, as any other work.

The last line is one JSON object, `sds.instance.rotation_shown`'s contract. It exits 0 once it
printed that, whatever it says, 2 when the ask or the command line is refused, and 3 when it
couldn't check: run it again, which finds what was started. No line repeats what was given, since a
value may have been given in a name's place, and an error is named by its type alone.
"""

import argparse
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import structlog

from sds.identity_and_secrets.inventory import ROTATED
from sds.identity_and_secrets.rotation_record import Stands, how_it_stands
from sds.instance.instance_secrets import client_of
from sds.instance.json_logs import configure_logging
from sds.instance.report_exposure import BadArgumentsError, QuietParser, the_instances_parts
from sds.instance.rotation_shown import RotationShown, text_of
from sds.instance.run_settings import INSTANCE_NAME
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wiring import Outside
from sds.intake.answers import ANOTHER_CLIENT, Taken
from sds.intake.wardens_ask import ask_for_a_rotation
from sds.members_and_directives.people import Client
from sds.orchestrator.beside_a_rotation import why_a_rotation_waits
from sds.orchestrator.place import rotation_of
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, read_stop

LOG = structlog.get_logger(__name__)

SHOWN: Final = 0
REFUSED: Final = 2
COULDNT_CHECK: Final = 3
ASK, SHOW = "ask", "show"
NOT_IN_FORM: Final = (
    "the command line isn't in its form: ask, with --settings, --client, --secret, --ask, and"
    " --by, or show, with --settings, --client, and --work; nothing given is"
    " repeated here, since it may hold a value"
)
NO_ROTATION: Final = "the record holds no rotation by the name given"


class _NotShownError(Exception):
    """What was asked can't be shown. `code` is the exit code, and `reason` is in fixed words."""

    def __init__(self, code: int, reason: str) -> None:
        super().__init__(reason)
        self.code, self.reason = code, reason


def main(
    argv: Sequence[str] | None = None,
    *,
    parts_of: Callable[[Settings], Outside] = the_instances_parts,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    configure_logging()
    try:
        given = _parser().parse_args(argv)
    except BadArgumentsError:
        # Not swallowed: it's refused, in words that repeat nothing given.
        LOG.error("the command is refused", reason=NOT_IN_FORM)
        return REFUSED
    try:
        settings = read_the_instances_settings(given.settings)
    except SettingsRefusedError as refusal:
        # Not the ask's refusal: a new container has no settings until they're placed.
        LOG.error("the settings can't be used", problems=list(refusal.problems))
        return COULDNT_CHECK
    configure_logging(settings.value_of(INSTANCE_NAME))
    client = client_of(settings)
    try:
        if given.client != client.name:
            raise _NotShownError(REFUSED, ANOTHER_CLIENT)
        outside = parts_of(settings)
        if given.what == ASK:
            shown = _asked(outside, client, given, now())
        else:
            shown = _shown(outside, client, given.work)
    except _NotShownError as error:
        # Not swallowed: said, with its own exit code.
        LOG.error("the rotation couldn't be shown", reason=error.reason)
        return error.code
    except Exception as error:
        # Not swallowed: said as couldn't check, by the error's type, since its text can hold a part
        # of the record's address, or of what was given.
        LOG.error("the rotation couldn't be shown", reason=type(error).__name__)
        return COULDNT_CHECK
    print(text_of(shown), flush=True)
    return SHOWN


def _parser() -> argparse.ArgumentParser:
    parser = QuietParser(
        prog="sds-rotate-secret", description="Rotate one secret.", allow_abbrev=False
    )
    uses = parser.add_subparsers(dest="what", required=True)
    ask = uses.add_parser(ASK, help="ask for a secret's rotation", allow_abbrev=False)
    show = uses.add_parser(SHOW, help="say how a rotation stands", allow_abbrev=False)
    for each in (ask, show):
        each.add_argument("--settings", type=Path, required=True, help="the instance's settings")
        each.add_argument("--client", required=True, help="the client whose instance this is")
    ask.add_argument("--secret", required=True, help="the secret's name, never its value")
    ask.add_argument("--ask", required=True, help="the ask's name: when it was first made")
    ask.add_argument("--by", required=True, help="the name of the Warden who asks")
    show.add_argument("--work", required=True, help="the rotation's name in the record")
    return parser


def _asked(
    outside: Outside, client: Client, given: argparse.Namespace, at: datetime
) -> RotationShown:
    secret = given.secret
    with outside.rotation_turn():
        # Read once it has its turn, since a stop may be set while it waits for that.
        stop = read_stop(outside.stop, Stage.INTAKE)
        if stop.switch is not Switch.CLEAR and secret in ROTATED:
            return RotationShown(client.name, secret, "", Stands.STOPPED, stop.reason, ROTATED)
        answer = ask_for_a_rotation(
            outside.record,
            client,
            whose=given.client,
            secret=secret,
            ask=given.ask,
            by=given.by,
            at=at,
        )
    if answer.taken is not Taken.STORED or answer.work is None:
        code = REFUSED if answer.taken is Taken.REFUSED else COULDNT_CHECK
        raise _NotShownError(code, answer.reason)
    return _shown(outside, client, answer.work)


def _shown(outside: Outside, client: Client, work: str) -> RotationShown:
    entries = outside.record.entries(work)
    opened = rotation_of(work, entries)
    if opened is None:
        raise _NotShownError(COULDNT_CHECK, NO_ROTATION)
    stands, why = how_it_stands(work, entries)
    if stands is Stands.NOT_ENDED:
        stop = read_stop(outside.stop, Stage.INTAKE)
        if stop.switch is not Switch.CLEAR:
            stands, why = Stands.STOPPED, stop.reason
        else:
            why = why_a_rotation_waits(work, entries, outside.record) or why
    return RotationShown(client.name, opened.secret, work, stands, why, ROTATED)
