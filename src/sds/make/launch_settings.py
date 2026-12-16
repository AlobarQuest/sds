"""Make's launch settings: the CPU and memory the landlord gives each launch Make starts, the
launch's time limit, and the install's time limit in it (D-155, D-163).

None has a default: an instance doesn't start without each (rule 20). Zero isn't allowed. Each
one's highest value is the landlord contract's bound, so a value can only narrow what the contract
allows (rule 32). `check_launch_setting` refuses a value its setting doesn't allow, and
`check_install_below_launch` an install's time limit that isn't below the launch's, since a launch
the landlord removes during its install would end the round for nothing (rule 21);
`check_the_install_is_below_the_launch` is that check on the instance's settings at its start. No
refusal holds a value.
"""

from typing import Final

from sds.identity_and_secrets.landlord_launch import (
    LONGEST_TIME_LIMIT_S,
    MOST_CPU_MILLICORES,
    MOST_MEMORY_MIB,
)
from sds.instance.kinds import WholeNumber, WrongTypeError
from sds.instance.settings import Settings, SettingsRefusedError

LAUNCH_CPU: Final = WholeNumber(
    name="make_launch_cpu_millicores",
    meaning="The CPU, in millicores, the landlord gives each launch Make starts.",
    lowest=1,
    highest=MOST_CPU_MILLICORES,
    zero_allowed=False,
)

LAUNCH_MEMORY: Final = WholeNumber(
    name="make_launch_memory_mib",
    meaning="The memory, in MiB, the landlord gives each launch Make starts.",
    lowest=1,
    highest=MOST_MEMORY_MIB,
    zero_allowed=False,
)

LAUNCH_TIME_LIMIT: Final = WholeNumber(
    name="make_launch_time_limit",
    meaning=(
        "The seconds a launch Make starts may last. When they pass, the landlord removes the"
        " launch."
    ),
    lowest=1,
    highest=LONGEST_TIME_LIMIT_S,
    zero_allowed=False,
)

INSTALL_TIME_LIMIT: Final = WholeNumber(
    name="make_install_time_limit",
    meaning=(
        "The seconds Make's install, or a command a model runs, may run in its launch. It's below"
        " the launch's time limit."
    ),
    lowest=1,
    highest=LONGEST_TIME_LIMIT_S,
    zero_allowed=False,
)

LAUNCH_SETTINGS: Final = (LAUNCH_CPU, LAUNCH_MEMORY, LAUNCH_TIME_LIMIT, INSTALL_TIME_LIMIT)

INSTALL_NOT_BELOW: Final = f"{INSTALL_TIME_LIMIT.name}: it isn't below {LAUNCH_TIME_LIMIT.name}"


def check_launch_setting(setting: WholeNumber, value: object) -> int:
    """The value, or a `ValueError` naming `setting` and its limit for a value it doesn't allow."""
    try:
        typed = setting.typed(value)
    except WrongTypeError:
        typed = None
    if typed is None or not setting.allows(typed):
        raise ValueError(f"{setting.name}: it isn't a whole number {setting.limit}")
    return typed


def check_install_below_launch(install_s: int, launch_s: int) -> None:
    """Raises a `ValueError` naming both settings unless the install's time limit is below the
    launch's."""
    if install_s >= launch_s:
        raise ValueError(INSTALL_NOT_BELOW)


def check_the_install_is_below_the_launch(settings: Settings) -> None:
    """`check_install_below_launch` on the instance's settings, refused as a setting is."""
    try:
        check_install_below_launch(
            settings.value_of(INSTALL_TIME_LIMIT), settings.value_of(LAUNCH_TIME_LIMIT)
        )
    except ValueError as refusal:
        raise SettingsRefusedError((INSTALL_NOT_BELOW,)) from refusal
