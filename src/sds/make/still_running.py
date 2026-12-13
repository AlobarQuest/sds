"""The names of a run's asks while the landlord answers that it's still running.

The landlord runs a launch's step once, and asking again for it answers that one run (rule 21), so
a run still running is asked again, with the same ask, on a later step. Each ask is a call of its
own name, so the record keeps every ask and its reply (rule 28). The asks aren't tries: each has
`this_round.TRIES` tries of its own, and Make's time limit bounds how many there are.
"""


def ask_names(name: str, count: int) -> tuple[str, ...]:
    """The names of the first `count` asks of the run named `name`: the first keeps the run's name,
    and each later one counts."""
    return tuple(name if number == 1 else f"{name}, ask {number}" for number in range(1, count + 1))
