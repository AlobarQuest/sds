"""`main`, the console script `sds-onboard`: onboards one of the client's members from the footprint
file the Warden writes (HQ decision D-174; rules 11, 21, 23, 30). Run it in the instance's
container, as the instance's user, with the instance's settings:

    sds-onboard --settings /etc/sds/settings.toml --footprint <file> --by "<the Warden's name>"

It reads the instance's settings and the footprint file (`onboarding_file`), and does the next step
of the member's onboarding (`sds.members_and_directives.onboard`) as the Warden named `--by`
(rule 11). The first run asks the landlord for the client's Change Manager, runs the readiness
checks, proposes the onboarding, and stops; the Warden runs it again once the client has answered in
Change Manager. A second run does no harm (rule 21). Run for a member that's onboarded, it proposes
what changed, by the same steps.

To propose taking over an app that already runs, the Warden also gives `--take-over <file>`, the
landlord's kept list of what that would take, and the footprint file names the same app and
databases by their ids at the hosting (`sds.members_and_directives.take_over_file`). Once the
client has approved that, a run with the same files changes nothing, and prints the approval that
the landlord's `move_app move` reads, as a line of its own before the log line. Once the app has
moved, the Warden runs it again with `--moved <file>` too, what the landlord's `move_app show`
printed within the last hour, and the member is onboarded
(`sds.members_and_directives.take_over_move`).

To see which checks run on the branches SDS pushes, the first run pushes one branch to the member's
repository at its default branch's head, waits for its checks, up to 30 minutes, and deletes it
(`sds.modules.github.pushed_checks`). It logs the branch's name before it pushes it and before it
deletes it (rule 25). It pushes nothing when the file says those checks hold a production secret, or
while the Warden's stop isn't clear (rule 35).

It reaches the record, the landlord, GitHub, and the app as the instance does: the record through
the instance's role, the landlord with the credential placed in the container, and GitHub on a
short-lived token for the member's one repository, asked of the landlord (rule 23). No secret is
on its command line or in a log line.

Each run ends in one JSON log line on stdout, which names the step and the file's answer about the
checks' secrets, and never repeats the file's text, a setting's value, or a row. Proposed or
awaiting the client's answer, it gives the address of the member's onboarding page in Change
Manager. When the file's footprint lacks something the one in force names, it names that: nothing is
removed. It exits 0 when the onboarding is on the record, or nothing changed, 4 when the client's
answer is awaited, 5 when the app has to be moved next, 2 when onboarding is refused (the file, the
settings, the landlord, the record, or the client), and 3 when it couldn't check.
"""

import argparse
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Final

import structlog

from sds.change_manager.onboarding_pages import onboarding_link
from sds.identity_and_secrets.https_sender import HttpsSender, no_redirect_opener
from sds.identity_and_secrets.landlord_create_caller import CreateCaller
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.instance.instance_secrets import sdk_for
from sds.instance.json_logs import configure_logging
from sds.instance.outside import outside_parts
from sds.instance.outside_settings import (
    CHANGE_MANAGER_CONTAINER,
    CHANGE_MANAGER_HOST,
    CLIENT_NAME,
    LANDLORD_HOST,
    the_landlords_host,
)
from sds.instance.places import BITWARDEN_TOKEN_FILE, LANDLORD_CREDENTIAL_FILE, WARDENS_STOP_FILE
from sds.instance.run_settings import INSTANCE_NAME, READ_TIMEOUT
from sds.instance.settings import Settings, SettingsRefusedError
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.members_and_directives.onboard import Onboarding, Outcome, Step, onboard
from sds.members_and_directives.onboarding_file import (
    CHECKS_HOLD_SECRETS,
    OnboardingFileError,
    checks_hold_secrets_from,
    creates_from,
    onboarding_from,
    takes_over_from,
)
from sds.members_and_directives.readiness_checks import Readers
from sds.members_and_directives.take_over_file import take_over_from
from sds.members_and_directives.take_over_move import moved_from
from sds.modules.github.branch_deleter import GitHubBranchDeleter
from sds.modules.github.onboarding_brancher import GitHubOnboardingBrancher
from sds.modules.github.pushed_checks import PushedChecks
from sds.modules.github.reader import GitHubReader
from sds.modules.github.repository_token import RepositoryToken
from sds.modules.health.reader import HealthReader
from sds.modules.https_redirect.reader import read_redirect
from sds.modules.running_commit.reader import RunningCommitReader
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, read_stop
from sds.record.member_parts import Onboarded
from sds.release.deployed import deployed_before

LOG = structlog.get_logger(__name__)

ON_THE_RECORD: Final = 0
REFUSED: Final = 2
COULDNT_CHECK: Final = 3
AWAITING_THE_CLIENT: Final = 4
AWAITING_THE_MOVE: Final = 5
EXIT_CODES: Final = {
    Step.ONBOARDED: ON_THE_RECORD,
    Step.ALREADY_ONBOARDED: ON_THE_RECORD,
    Step.PROPOSED: AWAITING_THE_CLIENT,
    Step.AWAITING: AWAITING_THE_CLIENT,
    Step.TO_MOVE: AWAITING_THE_MOVE,
    Step.REFUSED_BY_THE_CLIENT: REFUSED,
    Step.REFUSED: REFUSED,
    Step.COULDNT_CHECK: COULDNT_CHECK,
}
NEXT: Final = (
    "give the line before this one to the landlord's `move_app move`; once that passes, run this"
    " again with the same files, and `--moved` with what `move_app show` prints"
)


def instances_outbound(settings: Settings) -> Outbound:
    """The outbound guard as the instance's own commands use it: the landlord is its one private
    host."""
    return Outbound(
        HttpsSender(no_redirect_opener()), sleep=time.sleep, private=the_landlords_host(settings)
    )


def instances_creates(settings: Settings, outbound: Outbound) -> CreateCaller:
    """The landlord's creates, asked with the credential placed in the instance's container."""
    return CreateCaller(
        settings.value_of(LANDLORD_HOST),
        PlacedFile(LANDLORD_CREDENTIAL_FILE),
        outbound,
        timeout=settings.value_of(READ_TIMEOUT),
    )


def the_instances_onboarding(settings: Settings, clock: Callable[[], datetime]) -> Onboarding:
    """The member record, the landlord's creates, and the readers, as the instance builds them.
    Building them reaches nothing; the first read or ask connects."""
    outbound = instances_outbound(settings)
    outside = outside_parts(
        settings,
        token_file=BITWARDEN_TOKEN_FILE,
        sdk=sdk_for(settings),
        outbound=outbound,
        stop_file=WARDENS_STOP_FILE,
        landlord_credential_file=LANDLORD_CREDENTIAL_FILE,
    )
    timeout = settings.value_of(READ_TIMEOUT)
    creates = instances_creates(settings, outbound)

    def readers(footprint: Onboarded) -> Readers | None:
        repository = footprint.github()
        token = RepositoryToken(
            footprint.member.name, repository, footprint.resource, outside.landlord, clock
        ).token()
        if token is None:
            return None
        reader = GitHubReader(repository, token, outbound, timeout=timeout)
        pushed = PushedChecks(
            repository=repository,
            brancher=GitHubOnboardingBrancher(repository, token, outbound, timeout=timeout),
            reader=reader,
            deleter=GitHubBranchDeleter(repository, token, outbound, timeout=timeout),
            may_act=lambda: read_stop(outside.stop, Stage.INTAKE).switch is Switch.CLEAR,
            says=LOG.info,
            sleep=time.sleep,
            clock=time.monotonic,
        )
        return Readers(
            repository=reader,
            running_commit=lambda host, path: RunningCommitReader(
                host, path, outbound, timeout=timeout
            ).read(),
            health=lambda host, path: HealthReader(host, path, outbound, timeout=timeout).read(),
            https=lambda host: read_redirect(host, timeout=timeout),
            pushed_checks=pushed.ran,
            deployed=partial(deployed_before, outside.record, footprint.member),
        )

    return Onboarding(outside.member_record, creates, readers)


def main(
    argv: Sequence[str] | None = None,
    *,
    parts_of: Callable[[Settings, Callable[[], datetime]], Onboarding] = the_instances_onboarding,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    parser = argparse.ArgumentParser(
        prog="sds-onboard", description="Do the next step of onboarding one member."
    )
    parser.add_argument("--settings", type=Path, required=True, help="the instance's settings")
    parser.add_argument("--footprint", type=Path, required=True, help="the footprint's file")
    parser.add_argument("--take-over", type=Path, help="the landlord's list of what's taken over")
    parser.add_argument("--moved", type=Path, help="what the landlord printed of the app's move")
    parser.add_argument("--by", required=True, help="the name of the Warden running it")
    arguments = parser.parse_args(argv)
    configure_logging()
    try:
        settings = read_the_instances_settings(arguments.settings)
        configure_logging(settings.value_of(INSTANCE_NAME))
        text = _text_of(arguments.footprint, "the footprint file")
        kept = _text_if_given(arguments.take_over, "the landlord's list")
        shown = _text_if_given(arguments.moved, "the file of the app's move")
        by = Actor(ActorKind.WARDEN, arguments.by)
        footprint = onboarding_from(text, settings.value_of(CLIENT_NAME), by, now())
        creates = creates_from(
            text,
            footprint,
            settings.value_of(CHANGE_MANAGER_CONTAINER),
            settings.value_of(CHANGE_MANAGER_HOST),
        )
        checks_hold_secrets = checks_hold_secrets_from(text)
        take_over = take_over_from(kept, takes_over_from(text, footprint, creates), footprint)
        moved = None if shown is None else moved_from(shown)
    except SettingsRefusedError as refusal:
        LOG.error("onboarding is refused: the settings", problems=list(refusal.problems))
        return REFUSED
    except ValueError as error:
        # Not swallowed: refused, logged by the file's own words, which repeat no value, or by the
        # error's type alone.
        why = str(error) if type(error) is OnboardingFileError else type(error).__name__
        LOG.error(Step.REFUSED.value, reason=why)
        return REFUSED
    parts = parts_of(settings, now)
    outcome = onboard(footprint, creates, checks_hold_secrets, parts, take_over, moved)
    if outcome.approval:
        print(outcome.approval, flush=True)
    said = {
        "member": footprint.member.name,
        "by": by.name,
        CHECKS_HOLD_SECRETS: checks_hold_secrets,
    }
    _log(outcome, said, footprint.member.name, settings.value_of(CHANGE_MANAGER_HOST))
    return EXIT_CODES[outcome.step]


def _text_if_given(path: Path | None, what: str) -> str | None:
    return None if path is None else _text_of(path, what)


def _text_of(path: Path, what: str) -> str:
    try:
        return path.read_text()
    except (OSError, UnicodeError) as error:
        # Not swallowed: refused, named by the error's type alone.
        raise OnboardingFileError(f"{what} can't be read: {type(error).__name__}") from None


def _log(outcome: Outcome, said: dict[str, object], member: str, change_manager_host: str) -> None:
    if outcome.reason:
        said["reason"] = outcome.reason
    if outcome.left:
        said["left_the_footprint"] = list(outcome.left)
    if outcome.step is Step.TO_MOVE:
        said["next"] = NEXT
    if outcome.step in (Step.PROPOSED, Step.AWAITING):
        link = onboarding_link(member)
        if link is not None:
            said["approve_at"] = f"https://{change_manager_host}{link}"
    if outcome.step in (Step.REFUSED, Step.REFUSED_BY_THE_CLIENT, Step.COULDNT_CHECK):
        LOG.error(outcome.step.value, **said)
    else:
        LOG.info(outcome.step.value, **said)
