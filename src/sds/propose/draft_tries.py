"""The draft's tries: the most sends of Propose's draft call for one work's round (rule 21).

After the last, the draft station sends no more, and the work waits at Propose for its time limit,
which raises it as an alert. It has no default: an instance doesn't start without it (rule 20).
`MOST_TRIES` is the most the code allows, so the setting can only narrow it (rule 32).
"""

from typing import Final

from sds.instance.kinds import WholeNumber, WrongTypeError

MOST_TRIES: Final = 3

DRAFT_TRIES: Final = WholeNumber(
    name="propose_draft_tries",
    meaning=(
        "The most times a model is asked for a draft in one round of a work at Propose. After the"
        " last, the work waits for Propose's time limit."
    ),
    lowest=1,
    highest=MOST_TRIES,
    zero_allowed=False,
)


def check_draft_tries(tries: object) -> None:
    """Raise, naming the setting, for a number of tries the setting doesn't allow."""
    try:
        allowed = DRAFT_TRIES.allows(DRAFT_TRIES.typed(tries))
    except WrongTypeError:
        allowed = False
    if not allowed:
        raise ValueError(f"{DRAFT_TRIES.name}: the value given isn't one the setting allows")
