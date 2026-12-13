"""The names of a call's asks while it answers that it's still running, and the latest answer.

The landlord runs a launch's step once, and asking again for it answers that one run (rule 21);
the GitHub module answers the round's write running while the launch's step runs. So a call still
running is asked again, with the same ask, on a later step. Each ask is a call of its own name, so
the record keeps every ask and its reply (rule 28). The asks aren't tries: each has
`this_round.TRIES` tries of its own, and Make's time limit bounds how many there are.
"""

from collections.abc import Callable, Iterable

from sds.make.asking import Answered, Ask, answered
from sds.orchestrator.entries import Replied
from sds.orchestrator.stage_contract import Given, Returned


def ask_names(name: str, count: int) -> tuple[str, ...]:
    """The names of the first `count` asks of the call named `name`: the first keeps the call's
    name, and each later one counts."""
    return tuple(name if number == 1 else f"{name}, ask {number}" for number in range(1, count + 1))


def latest[T](
    given: Given,
    asks: Iterable[Ask],
    read: Callable[[Replied], T | None],
    running: Callable[[T], bool],
) -> Returned | Answered[T]:
    """The call while an ask has no reply, or the first answer that isn't still running. `asks`
    holds one ask more than has a reply, so there always is one."""
    found = (answered(given, ask, read) for ask in asks)
    return next(each for each in found if isinstance(each, Returned) or not running(each.answer))
