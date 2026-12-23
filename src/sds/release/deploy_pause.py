"""The pause before each try of a deploy ask after the first: Release's, and Watch and report's
when the app goes back after a failed health check (rule 21).

The landlord's own couldn't check is asked again, up to `TRIES` tries (`sds.release.deploy`,
`sds.watch_and_report.app_back`). The
wiring wraps the secret store module's station in `sds.orchestrator.paused_reads.PausedReads`,
pausing only the tries `is_a_later_deploy_try` names, so a brief outage at the landlord or Coolify
can't spend every try at once. The first try is asked at once: a deploy that starts shouldn't wait.

It has no default: an instance doesn't start without it (rule 20). Zero asks at once. Its ceiling is
ten minutes, so a value can't hold a deploy back for longer than that (rule 32).
`check_the_deploy_pause_fits` refuses at the instance's start a pause whose pauses, with the
running-commit read's (`sds.watch_and_report.read_pause`), aren't below Release's time limit, naming
the settings and the limit, and one whose pauses alone aren't below Watch and report's: tries that
can't all be asked within the limit would be past it before the last (rule 21).
"""

from typing import Final

from sds.instance.kinds import WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError
from sds.orchestrator.calls import Asked
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_of
from sds.release.deploy import DEPLOY
from sds.watch_and_report.app_back import ROLLBACK_DEPLOY
from sds.watch_and_report.read_pause import READ_PAUSE

DEPLOY_PAUSE_HIGHEST: Final = 10 * 60

DEPLOY_PAUSE: Final = WholeNumber(
    name="deploy_try_pause",
    meaning=(
        "The seconds each try of a deploy ask after the first waits before it's asked, at Release"
        " and for a rollback at Watch and report."
        " Zero asks at once."
    ),
    lowest=1,
    highest=DEPLOY_PAUSE_HIGHEST,
    zero_allowed=True,
)

_RELEASES: Final = TIME_LIMIT_SETTING_OF[Stage.RELEASE]
_WATCH_AND_REPORTS: Final = TIME_LIMIT_SETTING_OF[Stage.WATCH_AND_REPORT]
_DEPLOY_AT: Final = {Stage.RELEASE: DEPLOY, Stage.WATCH_AND_REPORT: ROLLBACK_DEPLOY}


def check_the_deploy_pause_fits(settings: Settings) -> None:
    """The deploy's `TRIES - 1` pauses and the running-commit read's `TRIES` are below Release's
    limit, or a refusal naming the settings and the limit. A read pause that alone isn't below the
    limit is refused by the read pause's own check. The rollback's deploy has the same pauses, which
    are below Watch and report's limit, or a refusal too."""
    reads = TRIES * settings.value_of(READ_PAUSE)
    pauses = (TRIES - 1) * settings.value_of(DEPLOY_PAUSE)
    if pauses >= settings.value_of(_WATCH_AND_REPORTS):
        raise SettingsRefusedError(
            (f"{DEPLOY_PAUSE.name}: {TRIES - 1} pauses aren't below {_WATCH_AND_REPORTS.name}",)
        )
    limit = settings.value_of(_RELEASES)
    if reads < limit <= reads + pauses:
        raise SettingsRefusedError(
            (
                f"{DEPLOY_PAUSE.name}: {TRIES - 1} pauses and {TRIES} of {READ_PAUSE.name} aren't"
                f" below {_RELEASES.name}",
            )
        )


def is_a_later_deploy_try(asked: Asked, /) -> bool:
    """Whether `asked` is a try of Release's or the rollback's deploy ask after the first, after
    any of the Warden's retries."""
    name = _DEPLOY_AT.get(asked.stage)
    number = None if name is None else try_of(asked.call.name, name)
    return number is not None and number > 1
