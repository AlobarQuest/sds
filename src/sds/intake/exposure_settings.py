"""The settings of an exposed credential SDS can't rotate: how often its notice is raised again, and
whether the Warden is told as well as the client, for the instance, with an optional value for each
member (rule 24; rules 20 and 32).

None has a default an instance starts without: the code declares the defaults (`RAISED_AGAIN_EVERY`,
daily, and the Warden told), and the settings file gives each value. Each range is the code's, and a
value can only narrow it (rule 32): a notice is raised again at least daily, never less often, and
a member's own interval is in the same range. A member named in `WARDEN_NOT_TOLD_FOR` has its
notices raised to the client alone, as the instance's switch turned off does for every member.
"""

from datetime import timedelta
from typing import Final

from sds.instance.kinds import LONGEST_NAME, Names, NumbersByName, Switch, WholeNumber

RAISED_AGAIN_EVERY: Final = timedelta(days=1)
AN_HOUR: Final = 60 * 60
_MOST: Final = int(RAISED_AGAIN_EVERY.total_seconds())

EXPOSURE_RAISED_AGAIN_EVERY: Final = WholeNumber(
    name="exposure_raised_again_every",
    meaning=(
        "The seconds after an exposed credential SDS can't rotate was last raised that it's raised"
        f" again, until the client marks it rotated. The default is daily, {_MOST}, the most."
    ),
    lowest=AN_HOUR,
    highest=_MOST,
    zero_allowed=False,
)
EXPOSURE_RAISED_AGAIN_EVERY_FOR: Final = NumbersByName(
    name="exposure_raised_again_every_for",
    meaning=(
        "The client's members, by name, each with its own seconds in place of"
        f" {EXPOSURE_RAISED_AGAIN_EVERY.name}, for a credential reported exposed for that member."
    ),
    longest=LONGEST_NAME,
    lowest=AN_HOUR,
    highest=_MOST,
)
EXPOSURE_TELLS_THE_WARDEN: Final = Switch(
    name="exposure_tells_the_warden",
    meaning=(
        "Whether an exposed credential SDS can't rotate is raised to the Warden, as an alert, as"
        " well as to the client, each time it's raised. The default is true."
    ),
)
EXPOSURE_WARDEN_NOT_TOLD_FOR: Final = Names(
    name="exposure_warden_not_told_for",
    meaning=(
        "The client's members, by name, whose exposed credentials are raised to the client alone,"
        " and not to the Warden."
    ),
    longest=LONGEST_NAME,
)

EXPOSURE_SETTINGS: Final = (
    EXPOSURE_RAISED_AGAIN_EVERY,
    EXPOSURE_RAISED_AGAIN_EVERY_FOR,
    EXPOSURE_TELLS_THE_WARDEN,
    EXPOSURE_WARDEN_NOT_TOLD_FOR,
)
