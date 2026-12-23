"""The pause before each try of Verify's member's checks read, and of Watch and report's, on a
rollback's revert commit (rule 21).

A required check still running at the candidate's commit is the GitHub module's own couldn't check,
so the read is asked again, up to `TRIES` tries. The wiring wraps the GitHub module's station in
`sds.orchestrator.paused_reads.PausedReads`, pausing only the tries `is_a_member_checks_read`
names, so each try waits this pause from when it was first asked, and `TRIES` tries span the
member's checks rather than one second. Watch and report asks new reads until its own time limit
(`sds.watch_and_report.revert`), so its reads only need the pause between them.

It has no default: an instance doesn't start without it (rule 20). Zero reads at once. Its ceiling
is fifteen minutes, so a value can't hold a read back for longer than that (rule 32).
`check_the_member_checks_pause_fits` refuses at the instance's start a pause whose `TRIES` pauses
aren't below Verify's time limit, naming the setting and the limit: a read whose tries can't all be
asked within the limit would be past it before its last try (rule 21).
"""

from typing import Final

from sds.instance.kinds import WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError
from sds.orchestrator.calls import Asked
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_of
from sds.verify.stage import MEMBER_CHECKS
from sds.watch_and_report.revert import CHECKS

MEMBER_CHECKS_PAUSE_HIGHEST: Final = 15 * 60

MEMBER_CHECKS_PAUSE: Final = WholeNumber(
    name="member_checks_read_pause",
    meaning=(
        "The seconds each try of a read of the member's checks waits before it's read, at Verify"
        " and for a rollback at Watch and report."
        " Zero reads at once."
    ),
    lowest=1,
    highest=MEMBER_CHECKS_PAUSE_HIGHEST,
    zero_allowed=True,
)

_LIMITS: Final = tuple(
    TIME_LIMIT_SETTING_OF[stage] for stage in (Stage.VERIFY, Stage.WATCH_AND_REPORT)
)


def check_the_member_checks_pause_fits(settings: Settings) -> None:
    """`TRIES` pauses are below Verify's limit and Watch and report's, or a refusal naming the
    setting and each limit they aren't below."""
    pauses = TRIES * settings.value_of(MEMBER_CHECKS_PAUSE)
    problems = tuple(
        f"{MEMBER_CHECKS_PAUSE.name}: {TRIES} pauses aren't below {limit.name}"
        for limit in _LIMITS
        if pauses >= settings.value_of(limit)
    )
    if problems:
        raise SettingsRefusedError(problems)


def is_a_member_checks_read(asked: Asked, /) -> bool:
    """Whether `asked` is a try of Verify's member's checks read, or of Watch and report's on a
    revert commit, after any of the Warden's retries."""
    names = {Stage.VERIFY: MEMBER_CHECKS, Stage.WATCH_AND_REPORT: CHECKS}
    name = names.get(asked.stage)
    return name is not None and try_of(asked.call.name, name) is not None
