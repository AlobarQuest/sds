"""The npm reporter's setting: how often it reads a member's dependencies (rules 20 and 32).

It has a default, so an instance starts without it. Its range is the code's, and a value can only
narrow it (rule 32): the longest is a day, so a known vulnerability is never looked for less often
than that (house rule 7).
"""

from typing import Final

from sds.instance.kinds import WholeNumber

NPM_READ_EVERY: Final = WholeNumber(
    name="npm_read_every",
    meaning=(
        "The seconds between two reads of a member's npm dependencies, from its repository and the"
        " npm registry."
    ),
    lowest=60,
    highest=24 * 60 * 60,
    zero_allowed=False,
    default=6 * 60 * 60,
)
