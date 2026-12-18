"""House rule 2's settings: the rotation age, and how often its lane runs (rules 20 and 32).

Neither has a default an instance starts without: the lane declares the house rule's defaults
(`rotation_lane.ROTATION_AGE`, `rotation_lane.LANE_EVERY`), and the settings file gives each value.
Each range is the code's, and a value can only narrow it (rule 32): the rotation age is at most the
house rule's 90 days, so a client's secrets may be rotated more often, never less.
"""

from typing import Final

from sds.instance.kinds import WholeNumber
from sds.intake.rotation_lane import LANE_EVERY
from sds.intake.rotation_lane import ROTATION_AGE as DEFAULT_AGE

A_DAY: Final = 24 * 60 * 60

ROTATION_AGE: Final = WholeNumber(
    name="rotation_age",
    meaning=(
        "The seconds after a secret SDS makes for itself last changed that house rule 2's lane"
        " reports it to be rotated. The house rule's default is 90 days, which is also the most."
    ),
    lowest=A_DAY,
    highest=int(DEFAULT_AGE.total_seconds()),
    zero_allowed=False,
)
ROTATION_LANE_EVERY: Final = WholeNumber(
    name="rotation_lane_every",
    meaning=(
        "The seconds between two runs of house rule 2's lane, which reads when each secret SDS"
        f" rotates last changed. The house rule's default is {int(LANE_EVERY.total_seconds())}."
    ),
    lowest=60,
    highest=A_DAY,
    zero_allowed=False,
)

ROTATION_SETTINGS: Final = (ROTATION_AGE, ROTATION_LANE_EVERY)
