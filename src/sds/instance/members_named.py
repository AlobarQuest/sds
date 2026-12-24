"""The settings that name a client's members, held to the members the record knows (rule 20).

Such a setting turns something off, or changes it, for the members it names. One that names a member
the record doesn't know would do nothing, and say nothing, so the instance refuses to start on it,
naming the setting and the member. The record knows a member once it holds an entry about it, so one
may be named from when its onboarding is proposed.
"""

from collections.abc import Iterable
from typing import Any, Final

from sds.instance.kinds import Setting
from sds.instance.settings import Settings, SettingsRefusedError
from sds.intake.backup_settings import HOUSE_RULE_5_OFF
from sds.intake.exposure_settings import (
    EXPOSURE_RAISED_AGAIN_EVERY_FOR,
    EXPOSURE_WARDEN_NOT_TOLD_FOR,
)
from sds.intake.restart_settings import HOUSE_RULE_4_OFF

NAME_MEMBERS: Final = (
    HOUSE_RULE_4_OFF,
    HOUSE_RULE_5_OFF,
    EXPOSURE_RAISED_AGAIN_EVERY_FOR,
    EXPOSURE_WARDEN_NOT_TOLD_FOR,
)


def names_a_member(settings: Settings) -> bool:
    return any(_named_by(setting, settings) for setting in NAME_MEMBERS)


def _named_by(setting: Setting[Any], settings: Settings) -> frozenset[str]:
    return frozenset(settings.value_of(setting))


def check_the_members_named(settings: Settings, known: Iterable[str]) -> None:
    """Refuse each of these settings that names a member not in `known`, all in one refusal. A
    member's name has no secret's shape, which its setting's kind sees to."""
    members = frozenset(known)
    problems = tuple(
        f"{setting.name}: it names {name}, an app the record doesn't know"
        for setting in NAME_MEMBERS
        for name in sorted(_named_by(setting, settings) - members)
    )
    if problems:
        raise SettingsRefusedError(problems)
