"""How long a held change waits before it's raised to the Warden again (rule 21, D-156), and the
count of whole periods since its hold began.

A hold never expires on its own, so held work is raised again once each period passes, counted
from its round's `Held` entry. The setting has no default: an instance doesn't start without it
(rule 20). Zero isn't allowed, since a held change never waits silently and a zero period means
nothing. Its range is a minute to 30 days, and a value can only narrow within it (rule 32).
"""

from datetime import datetime, timedelta
from typing import Final

from sds.instance.kinds import WholeNumber, WrongTypeError

THIRTY_DAYS: Final = 30 * 24 * 60 * 60

RAISE_HELD_AGAIN_AFTER: Final = WholeNumber(
    name="raise_held_again_after",
    meaning=(
        "The seconds a held change waits, counted from its hold, before it's raised to the Warden"
        " again, and again after each such period."
    ),
    lowest=60,
    highest=THIRTY_DAYS,
    zero_allowed=False,
)


def check_period(period: object) -> timedelta:
    """The period, or a raise naming the setting for a value the setting doesn't allow."""
    try:
        allowed = RAISE_HELD_AGAIN_AFTER.allows(RAISE_HELD_AGAIN_AFTER.typed(period))
    except WrongTypeError:
        allowed = False
    if not allowed:
        raise ValueError(f"{RAISE_HELD_AGAIN_AFTER.name}: the value given isn't one it allows")
    assert isinstance(period, int)
    return timedelta(seconds=period)


def periods_held(held_at: datetime, now: datetime, every: timedelta) -> int:
    """The whole periods of `every` from `held_at` to `now`, never below 0."""
    return max((now - held_at) // every, 0)
