"""`main`, the console script `sds-show-onboarding`: says where one member's onboarding stands, by
what the instance can see, and changes nothing. The server's own command runs it, in the instance's
container, as the instance's user, and joins it with the rest
(`deploy/server/onboarding_status.py`; `docs/operations/onboard-a-client.md`):

    sds-show-onboarding --settings /etc/sds/settings.toml --member <name>

Its last line is one JSON object, `sds.instance.onboarding_steps`' contract, which gives a part that
couldn't be read as couldn't check. It exits 0 once it printed that, whatever it says, 2 when the
settings are refused, and 3 when nothing could be read. No line holds a secret or a row's text (rule
23).
"""

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

import structlog

from sds.instance.json_logs import configure_logging
from sds.instance.onboarding_judged import Reads, where_it_stands
from sds.instance.onboarding_steps import text_of
from sds.instance.outside_settings import CLIENT_NAME
from sds.instance.report_exposure import the_instances_parts
from sds.instance.run_settings import INSTANCE_NAME
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.intake.backup_settings import HOUSE_RULE_5_OFF
from sds.record.member_entries import MemberName

LOG = structlog.get_logger(__name__)

SHOWN: Final = 0
REFUSED: Final = 2
COULDNT_CHECK: Final = 3


def main(
    argv: Sequence[str] | None = None,
    *,
    parts_of: Callable[[Settings], Reads] = the_instances_parts,
) -> int:
    parser = argparse.ArgumentParser(
        prog="sds-show-onboarding", description="Say where a member's onboarding stands."
    )
    parser.add_argument("--settings", type=Path, required=True, help="the instance's settings")
    parser.add_argument("--member", required=True, help="the member's name")
    arguments = parser.parse_args(argv)
    configure_logging()
    try:
        settings = read_the_instances_settings(arguments.settings)
    except SettingsRefusedError as refusal:
        LOG.error("the settings are refused", problems=list(refusal.problems))
        return REFUSED
    configure_logging(settings.value_of(INSTANCE_NAME))
    try:
        member = MemberName(client=settings.value_of(CLIENT_NAME), name=arguments.member)
        off = settings.value_of(HOUSE_RULE_5_OFF)
        shown = where_it_stands(parts_of(settings), member, off)
    except Exception as error:
        # Not swallowed: said as couldn't check, by the error's type, since its text can hold a part
        # of the record's address.
        LOG.error("the onboarding couldn't be shown", reason=type(error).__name__)
        return COULDNT_CHECK
    print(text_of(shown), flush=True)
    return SHOWN
