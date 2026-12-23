"""The pause before each try of a rotation's switch after the first (rule 21).

The switch's couldn't check is asked again, up to `TRIES` tries (`rotation_steps`). The wiring puts
`sds.orchestrator.paused_reads.PausedReads` in front of the secret store module's station for the
tries `is_a_later_switch_try` names, so an outage at the store shorter than the pauses can't spend
every try. The first try, and the first after the Warden's retry, is asked at once.

It has a default, so a settings file without it still works, and it can't be turned off. Its range
is ten seconds to ten minutes (rule 32). `switch_pause` holds all the pauses together below
Release's time limit, whatever that limit is: a limit an existing file sets is never refused for a
pause it doesn't name."""

from typing import Final

from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.rotation_record import is_a_switch
from sds.instance.kinds import WholeNumber
from sds.instance.settings import Settings
from sds.orchestrator.calls import Asked
from sds.orchestrator.limit_settings import TIME_LIMIT_SETTING_OF
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_of

SWITCH_PAUSE: Final = WholeNumber(
    name="rotation_switch_pause",
    meaning=(
        "The seconds each try of a rotation's switch after the first waits before it's asked, at"
        " Release. It's shortened to fit release_time_limit."
    ),
    lowest=10,
    highest=10 * 60,
    zero_allowed=False,
    default=5 * 60,
)


def switch_pause(settings: Settings) -> int:
    """The setting, or the most whose `TRIES - 1` pauses are below Release's time limit."""
    limit = settings.value_of(TIME_LIMIT_SETTING_OF[Stage.RELEASE])
    return min(settings.value_of(SWITCH_PAUSE), (limit - 1) // (TRIES - 1))


def is_a_later_switch_try(asked: Asked, /) -> bool:
    """Whether `asked` is a try of a rotation's switch after the first, after any of the Warden's
    retries."""
    if not is_a_switch(asked.call):
        return False
    number = try_of(asked.call.name, Step.SWITCH.value)
    return number is not None and number > 1
