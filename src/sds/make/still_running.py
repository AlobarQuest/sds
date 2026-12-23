"""The names of a call's asks while it answers that it's still running, and the latest answer.

The landlord runs a launch's step once, and asking again for it answers that one run (rule 21);
the GitHub module answers the round's write running while the launch's step runs. So a call still
running is asked again, with the same ask, on a later step. Each ask is a call of its own name, so
the record keeps every ask and its reply (rule 28), and each has `this_round.TRIES` tries of its
own. Each ask after the first waits a pause before it reaches the module
(`sds.make.step_ask_pause`), which bounds how many asks one step has, unless the pause is set to
zero: then only Make's time limit does.

`ask_names` is the one place the names are made, and `is_a_later_ask` reads them back.
"""

import re
from collections.abc import Callable, Iterable
from typing import Final

from sds.make.asking import Answered, Ask, answered
from sds.orchestrator.entries import Replied
from sds.orchestrator.stage_contract import Given, Returned

_ASK: Final = ", ask {}"
_NUMBERED: Final = re.compile(re.escape(_ASK).replace(r"\{\}", "[1-9][0-9]*"))


def ask_names(name: str, count: int) -> tuple[str, ...]:
    """The names of the first `count` asks of the call named `name`: the first keeps the call's
    name, and each later one counts."""
    numbers = range(1, count + 1)
    return tuple(name if number == 1 else name + _ASK.format(number) for number in numbers)


def is_a_later_ask(named: str, name: str) -> bool:
    """Whether `named` is an ask after the first of the call named `name`, or a try of one, under
    any attempt and any count of the Warden's retries, which come after the ask's number."""
    return named.startswith(name) and _NUMBERED.match(named, len(name)) is not None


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
