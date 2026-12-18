"""Add onboarding's entry by hand, until B7's onboarding asks exist (rules 11, 21, 30).

Run in the instance's container, as the instance's user:

    python -m sds.members_and_directives.onboard_by_hand \\
        --settings /etc/sds/settings.toml --footprint <file> --by "<the person's name>"

It reads the instance's settings for its client and its record, reads onboarding's entry from the
footprint file (`onboarding_file`), and adds it through the member's record's one path, as done by
hand by the Warden named `--by`. The same entry added again, by the same name, adds nothing, so a
second run does no harm; an entry that differs from the one kept, or the same footprint by another
name, is refused as a conflict, and nothing changes: the entry names who did it (rule 11). The
record adds it only once the client has approved the onboarding proposed last, with this footprint
(D-174; `sds.record.onboarding_approval`); otherwise it's refused, and nothing changes.

Each outcome is one JSON log line, which never repeats the file's text or a setting's value. It
exits 0 when the entry is on the record, 2 when it's refused, and 1 when the record couldn't be
reached or added to.
"""

import argparse
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import structlog

from sds.identity_and_secrets.https_sender import HttpsSender, no_redirect_opener
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.json_logs import configure_logging
from sds.instance.outside import outside_parts
from sds.instance.outside_settings import CLIENT_NAME
from sds.instance.places import BITWARDEN_TOKEN_FILE, LANDLORD_CREDENTIAL_FILE, WARDENS_STOP_FILE
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.members_and_directives.onboarding_file import OnboardingFileError, onboarding_from
from sds.modules.bitwarden.sdk import real_sdk
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import ConflictError
from sds.record.errors import RefusedOnboardingError
from sds.record.member_record import MemberRecord

LOG = structlog.get_logger(__name__)

ON_THE_RECORD: Final = 0
NOT_ADDED: Final = 1
REFUSED: Final = 2


def the_instances_member_record(settings: Settings) -> MemberRecord:
    """The instance's own member record, opened as the instance opens it. Building it reaches
    nothing; the first read connects."""
    return outside_parts(
        settings,
        token_file=BITWARDEN_TOKEN_FILE,
        sdk=real_sdk,
        outbound=Outbound(HttpsSender(no_redirect_opener()), sleep=time.sleep),
        stop_file=WARDENS_STOP_FILE,
        landlord_credential_file=LANDLORD_CREDENTIAL_FILE,
    ).member_record


def main(
    argv: Sequence[str] | None = None,
    *,
    member_record_of: Callable[[Settings], MemberRecord] = the_instances_member_record,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    parser = argparse.ArgumentParser(description="Add onboarding's entry by hand.")
    parser.add_argument("--settings", type=Path, required=True, help="the instance's settings")
    parser.add_argument("--footprint", type=Path, required=True, help="the footprint's file")
    parser.add_argument("--by", required=True, help="the name of the person adding it")
    arguments = parser.parse_args(argv)
    configure_logging()
    try:
        settings = read_the_instances_settings(arguments.settings)
        text = arguments.footprint.read_text()
        by = Actor(ActorKind.WARDEN, arguments.by)
        entry = onboarding_from(text, settings.value_of(CLIENT_NAME), by, now())
    except SettingsRefusedError as refusal:
        LOG.error("onboarding's entry is refused: the settings", problems=list(refusal.problems))
        return REFUSED
    except (OSError, UnicodeError) as error:
        # Not swallowed: refused, logged by the error's type alone.
        why = f"the footprint file can't be read: {type(error).__name__}"
        LOG.error("onboarding's entry is refused", reason=why)
        return REFUSED
    except ValueError as error:
        # Not swallowed: refused, logged by the file's own words, which repeat no value, or by the
        # error's type alone.
        why = str(error) if type(error) is OnboardingFileError else type(error).__name__
        LOG.error("onboarding's entry is refused", reason=why)
        return REFUSED
    try:
        member_record_of(settings).add(entry)
    except ConflictError:
        # Not swallowed: refused, and the entry kept stays as it was.
        LOG.error("onboarding's entry is refused: another is on the record for the member")
        return REFUSED
    except RefusedOnboardingError:
        # Not swallowed: refused, and nothing is added before the client's approval.
        LOG.error("onboarding's entry is refused: the client hasn't approved this footprint")
        return REFUSED
    except Exception as error:
        # Not swallowed: not added, logged by the error's type alone, which repeats no row.
        LOG.error("onboarding's entry couldn't be added", error=type(error).__name__)
        return NOT_ADDED
    LOG.info("onboarding's entry is on the record", member=entry.member.name, by=by.name)
    return ON_THE_RECORD


if __name__ == "__main__":
    raise SystemExit(main())
