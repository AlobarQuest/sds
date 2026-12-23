"""House rule 4's settings: the members it's turned off for, how often its lane runs, and how many
restarts it may start for one app within a window (rules 20 and 32).

None has a default: an instance doesn't start without each (rule 20). Each range is the code's, and
a value can only narrow it (rule 32): a member named in `HOUSE_RULE_4_OFF` has no restart, and zero
`RESTART_ATTEMPTS` starts none. Neither keeps an app that's down from being reported to the Warden.
"""

from typing import Final

from sds.instance.kinds import LONGEST_NAME, Names, WholeNumber

A_WEEK: Final = 7 * 24 * 60 * 60

HOUSE_RULE_4_OFF: Final = Names(
    name="restarts_off_for",
    meaning=(
        "The client's members, by name, that house rule 4 is turned off for: an app of theirs"
        " that's down is reported to the Warden, and isn't restarted."
    ),
    longest=LONGEST_NAME,
)
RESTART_LANE_EVERY: Final = WholeNumber(
    name="restart_lane_every",
    meaning="The seconds between two runs of house rule 4's lane, which reads each app's health.",
    lowest=30,
    highest=24 * 60 * 60,
    zero_allowed=False,
)
RESTART_ATTEMPTS: Final = WholeNumber(
    name="restart_attempts",
    meaning=(
        "The restarts house rule 4 may start for one member's app within restart_window. Past"
        " them, the lane raises an alert instead. Zero starts none. An app that's down is reported"
        " either way."
    ),
    lowest=1,
    highest=20,
    zero_allowed=True,
)
RESTART_WINDOW: Final = WholeNumber(
    name="restart_window",
    meaning="The seconds over which restart_attempts are counted, back from each run of the lane.",
    lowest=60,
    highest=A_WEEK,
    zero_allowed=False,
)

RESTART_SETTINGS: Final = (HOUSE_RULE_4_OFF, RESTART_LANE_EVERY, RESTART_ATTEMPTS, RESTART_WINDOW)
