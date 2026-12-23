"""The heartbeat's settings: how often it's sent, and how late what it rests on may be before it's
late (rules 20, 21, and 32). Each has a default, so a file may leave it out, and none can be turned
off. `sds.instance.runner_health` says what each time is measured from."""

from typing import Final

from sds.instance.kinds import WholeNumber

HEARTBEAT_EVERY: Final = WholeNumber(
    name="heartbeat_every",
    meaning="The seconds between two of the instance's heartbeats.",
    lowest=30,
    highest=300,
    zero_allowed=False,
    default=60,
)
PASS_TIME_LIMIT: Final = WholeNumber(
    name="pass_time_limit",
    meaning=(
        "The seconds a pass of the runner may take, after the wait before it, until the instance"
        " isn't ready."
    ),
    lowest=60,
    highest=3600,
    zero_allowed=False,
    default=900,
)
LANE_TIME_LIMIT: Final = WholeNumber(
    name="lane_time_limit",
    meaning="The seconds one run of a lane may take until the lane is late.",
    lowest=60,
    highest=6 * 60 * 60,
    zero_allowed=False,
    default=1800,
)
ALERT_PATH_TIME_LIMIT: Final = WholeNumber(
    name="alert_path_time_limit",
    meaning=(
        "The seconds the path to alert-hub may go with nothing taken before a pass checks it again,"
        " and may go unknown until no heartbeat is sent."
    ),
    lowest=60,
    highest=3600,
    zero_allowed=False,
    default=900,
)

HEARTBEAT_SETTINGS: Final = (
    HEARTBEAT_EVERY,
    PASS_TIME_LIMIT,
    LANE_TIME_LIMIT,
    ALERT_PATH_TIME_LIMIT,
)
