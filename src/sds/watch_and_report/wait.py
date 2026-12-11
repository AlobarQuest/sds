"""The wait: how long Watch and report waits, from the work's arrival there, before it reads the
running commit again for an app Release deployed (D-149). Only the read waits; the round branches'
deletes don't.

It has no default: an instance doesn't start without it (rule 20). Zero reads at once. Its
ceiling is a day, so a value can't hold the read back for longer than that (rule 32). Where it
meets the time limits, `check_wait` refuses a wait that isn't below Watch and report's own limit,
since work held back for its whole limit would be past it before its read was asked (rule 21). The
time a wait below the limit leaves for the read and its tries isn't checked.
"""

from datetime import timedelta
from typing import Final

from sds.instance.kinds import WholeNumber, WrongTypeError

A_DAY: Final = 24 * 60 * 60

WAIT: Final = WholeNumber(
    name="watch_and_report_wait",
    meaning=(
        "The seconds Watch and report waits, from the work's arrival there, before it reads"
        " again the commit an app Release deployed runs. Zero reads at once."
    ),
    lowest=1,
    highest=A_DAY,
    zero_allowed=True,
)


def check_wait(wait: object, limit: timedelta) -> timedelta:
    """The wait, or a raise naming the setting: for a value the setting doesn't allow, or one that
    isn't below `limit`, Watch and report's time limit."""
    try:
        allowed = WAIT.allows(WAIT.typed(wait))
    except WrongTypeError:
        allowed = False
    if not allowed:
        raise ValueError(f"{WAIT.name}: the value given isn't one the setting allows")
    assert isinstance(wait, int)
    waited = timedelta(seconds=wait)
    if waited >= limit:
        raise ValueError(f"{WAIT.name}: the wait isn't below Watch and report's time limit")
    return waited
