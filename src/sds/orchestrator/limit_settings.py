"""Each stage's time limit, in seconds, as one of the instance's settings (rule 21).

There's one setting for each `Stage`, named for it. None has a default: an instance doesn't start
without each (rule 20). Zero isn't allowed. The ceiling is seven days, so a value can't hold an
alert back for longer than that (rule 32). `check_time_limit` refuses a value its stage's setting
doesn't allow. `check_the_wait_is_below_watch_and_reports_limit` runs `check_wait` on the
instance's settings at its start: work held back for its whole limit would be past it before its
read was asked. No refusal holds a value.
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
