"""The settings of the lane that puts Change Manager's credential back: how often it checks, and how
long the check may go without passing until it's raised (rules 20, 21, and 32). Each has a default,
so a file may leave it out, and neither can turn the lane off."""

from typing import Final

from sds.instance.kinds import WholeNumber

CREDENTIAL_CHECK_EVERY: Final = WholeNumber(
    name="credential_check_every",
    meaning=(
        "The seconds between two checks that the instance takes the credential Change Manager"
        " holds."
    ),
    lowest=60,
    highest=3600,
    zero_allowed=False,
    default=300,
)
CREDENTIAL_CHECK_TIME_LIMIT: Final = WholeNumber(
    name="credential_check_time_limit",
    meaning=(
        "The seconds the check of Change Manager's credential may go without passing until it's"
        " raised."
    ),
    lowest=60,
    highest=3600,
    zero_allowed=False,
    default=900,
)

CREDENTIAL_SETTINGS: Final = (CREDENTIAL_CHECK_EVERY, CREDENTIAL_CHECK_TIME_LIMIT)
