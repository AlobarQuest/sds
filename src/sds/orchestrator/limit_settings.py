"""Each stage's time limit, in seconds, as one of the instance's settings (rule 21).

There's one setting for each `Stage`, named for it. None has a default: an instance doesn't start
without each (rule 20). Zero isn't allowed. The ceiling is seven days, so a value can't hold an
alert back for longer than that (rule 32). `check_time_limit` refuses a value its stage's setting
doesn't allow. `check_the_wait_is_below_watch_and_reports_limit` runs `check_wait` on the
instance's settings at its start: work held back for its whole limit would be past it before its
read was asked.

`DECIDE_REMINDER_AFTER` is the seconds the client's wait at Decide runs before the client is
reminded (rule 21). It has no default either, its range is a time limit's, and
`check_the_reminder_is_below_decides_limit` refuses it at the instance's start unless it's below
Decide's time limit: a reminder at or past the limit would come after the version expired. No
refusal holds a value.
"""

from collections.abc import Mapping
from datetime import timedelta
from types import MappingProxyType
from typing import Final

from sds.instance.kinds import WholeNumber, WrongTypeError
from sds.instance.settings import Settings, SettingsRefusedError
from sds.orchestrator.stages import Stage
from sds.watch_and_report.wait import WAIT, check_wait

SEVEN_DAYS: Final = 7 * 24 * 60 * 60


def _setting_for(stage: Stage) -> WholeNumber:
    return WholeNumber(
        name=f"{stage.value.lower().replace(' ', '_')}_time_limit",
        meaning=(
            f"The seconds work may wait at {stage.value}. Work waiting there longer is raised as"
            " an alert."
        ),
        lowest=1,
        highest=SEVEN_DAYS,
        zero_allowed=False,
    )


TIME_LIMIT_SETTING_OF: Final[Mapping[Stage, WholeNumber]] = MappingProxyType(
    {stage: _setting_for(stage) for stage in Stage}
)

TIME_LIMIT_SETTINGS: Final = tuple(TIME_LIMIT_SETTING_OF.values())

_WATCH_AND_REPORTS: Final = TIME_LIMIT_SETTING_OF[Stage.WATCH_AND_REPORT]

WAIT_NOT_BELOW: Final = f"{WAIT.name}: it isn't below {_WATCH_AND_REPORTS.name}"

DECIDE_REMINDER_AFTER: Final = WholeNumber(
    name="decide_reminder_after",
    meaning=(
        "The seconds work may wait at Decide for the client's answer before the client is"
        " reminded. It's below decide_time_limit, when the proposal version expires."
    ),
    lowest=1,
    highest=SEVEN_DAYS,
    zero_allowed=False,
)

_DECIDES: Final = TIME_LIMIT_SETTING_OF[Stage.DECIDE]

REMINDER_NOT_BELOW: Final = f"{DECIDE_REMINDER_AFTER.name}: it isn't below {_DECIDES.name}"


def check_time_limit(stage: Stage, value: object) -> timedelta:
    """The limit, or a `ValueError` naming `stage`'s setting and its range for a value it doesn't
    allow."""
    setting = TIME_LIMIT_SETTING_OF[stage]
    try:
        allowed = setting.allows(setting.typed(value))
    except WrongTypeError:
        allowed = False
    if not allowed:
        raise ValueError(f"{setting.name}: it isn't a whole number {setting.limit}")
    assert isinstance(value, int)
    return timedelta(seconds=value)


def check_the_wait_is_below_watch_and_reports_limit(settings: Settings) -> None:
    """`check_wait` on the instance's settings, refused as a setting is, naming both."""
    try:
        check_wait(
            settings.value_of(WAIT),
            timedelta(seconds=settings.value_of(_WATCH_AND_REPORTS)),
        )
    except ValueError as refusal:
        raise SettingsRefusedError((WAIT_NOT_BELOW,)) from refusal


def check_the_reminder_is_below_decides_limit(settings: Settings) -> None:
    """The reminder at Decide is below Decide's time limit, or a refusal naming both."""
    if settings.value_of(DECIDE_REMINDER_AFTER) >= settings.value_of(_DECIDES):
        raise SettingsRefusedError((REMINDER_NOT_BELOW,))
