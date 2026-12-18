"""The pause before each try of Verify's member's checks read (rule 21).

A required check still running at the candidate's commit is the GitHub module's own couldn't check,
so the read is asked again, up to `TRIES` tries. The wiring wraps the GitHub module's station in
`sds.orchestrator.paused_reads.PausedReads`, pausing only the tries `is_a_member_checks_read`
names, so each try waits this pause from when it was first asked, and `TRIES` tries span the
member's checks rather than one second.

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
from sds.orchestrator.this_round import TRIES, try_name
from sds.verify.stage import MEMBER_CHECKS

MEMBER_CHECKS_PAUSE_HIGHEST: Final = 15 * 60

MEMBER_CHECKS_PAUSE: Final = WholeNumber(
    name="member_checks_read_pause",
    meaning=(
        "The seconds each try of Verify's read of the member's checks waits before it's read."
        " Zero reads at once."
    ),
    lowest=1,
    highest=MEMBER_CHECKS_PAUSE_HIGHEST,
    zero_allowed=True,
)

_VERIFYS: Final = TIME_LIMIT_SETTING_OF[Stage.VERIFY]
_TRIES: Final = frozenset(try_name(MEMBER_CHECKS, number) for number in range(1, TRIES + 1))


def check_the_member_checks_pause_fits(settings: Settings) -> None:
    """`TRIES` pauses are below Verify's limit, or a refusal naming the setting and the limit."""
    if TRIES * settings.value_of(MEMBER_CHECKS_PAUSE) >= settings.value_of(_VERIFYS):
        raise SettingsRefusedError(
            (f"{MEMBER_CHECKS_PAUSE.name}: {TRIES} pauses aren't below {_VERIFYS.name}",)
        )


def is_a_member_checks_read(asked: Asked, /) -> bool:
    """Whether `asked` is a try of Verify's member's checks read."""
    return asked.stage is Stage.VERIFY and asked.call.name in _TRIES
