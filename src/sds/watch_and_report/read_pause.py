"""The pause before each read of the commit an app runs: Release's after its deploy, and Watch and
report's, after the release and in a rollback (rule 21).

The wiring wraps the running-commit station in `sds.orchestrator.paused_reads.PausedReads`, so each
try of a read waits this pause from when it was first asked. Two reads at Watch and report don't
(`slower_reads`): one that waits past the time limit, and the first after the Warden's retry.

It has no default: an instance doesn't start without it (rule 20). Zero reads at once. Its ceiling
is ten minutes, so a value can't hold a read back for longer than that (rule 32).
`check_the_read_pause_fits` refuses at the instance's start a pause whose `TRIES` pauses aren't
below Release's time limit, or, after Watch and report's wait, below Watch and report's, naming the
setting and the limit: a read whose tries can't all be asked within the limit would be past it
before its last try (rule 21). The runner's own wait between passes, which can make a try wait
longer than the pause, isn't counted.
"""

from typing import Final

from sds.instance.kinds import WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.wait import WAIT

READ_PAUSE_HIGHEST: Final = 10 * 60

READ_PAUSE: Final = WholeNumber(
    name="running_commit_read_pause",
    meaning=(
        "The seconds each try of a read of the commit an app runs waits before it's read, at"
        " Release and at Watch and report. Zero reads at once."
    ),
    lowest=1,
    highest=READ_PAUSE_HIGHEST,
    zero_allowed=True,
)

_RELEASES: Final = TIME_LIMIT_SETTING_OF[Stage.RELEASE]
_WATCH_AND_REPORTS: Final = TIME_LIMIT_SETTING_OF[Stage.WATCH_AND_REPORT]


def check_the_read_pause_fits(settings: Settings) -> None:
    """`TRIES` pauses are below Release's limit, and Watch and report's wait and `TRIES` pauses
    below its limit, since its first read waits the wait; or a refusal naming the setting and each
    limit they aren't below."""
    tries = TRIES * settings.value_of(READ_PAUSE)
    problems = []
    if tries >= settings.value_of(_RELEASES):
        problems.append(f"{READ_PAUSE.name}: {TRIES} pauses aren't below {_RELEASES.name}")
    wait, limit = settings.value_of(WAIT), settings.value_of(_WATCH_AND_REPORTS)
    # A wait that alone isn't below the limit is refused by the wait's own check.
    if wait < limit <= wait + tries:
        problems.append(
            f"{READ_PAUSE.name}: {WAIT.name} and {TRIES} pauses aren't below"
            f" {_WATCH_AND_REPORTS.name}"
        )
    if problems:
        raise SettingsRefusedError(tuple(problems))
