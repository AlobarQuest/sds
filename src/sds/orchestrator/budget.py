"""A model's budget on one piece of work: attempts and cost. Both are settings, with no default."""

from dataclasses import dataclass

from sds.orchestrator.place import Place


@dataclass(frozen=True)
class Budget:
    """`attempts` bounds the failed rounds and the model calls at Make, each on its own. A round
    rebuilt because the default branch moved (`Place.rebuilt_rounds`) isn't a failed round, so it's
    never counted.

    `cost` is counted in whatever the model station's replies count it in.
    """

    attempts: int
    cost: int

    def __post_init__(self) -> None:
        if type(self.attempts) is not int or self.attempts < 1:
            raise ValueError(f"attempts isn't a whole number of at least 1: {self.attempts!r}")
        if type(self.cost) is not int or self.cost < 0:
            raise ValueError(f"cost isn't a whole number of at least 0: {self.cost!r}")

    def refuses_a_round(self, place: Place) -> str | None:
        """Why no further round may start, or None. A cost that something was spent of and that's
        used refuses it, however many model calls there were; a cost of 0 that nothing was spent of
        allows no model call, and leaves rounds with no model to the attempts."""
        if place.round - len(place.rebuilt_rounds) >= self.attempts:
            return f"all {self.attempts} attempts failed"
        if place.model_calls == 0 and place.cost == 0:
            return None
        return self.refuses_a_model_call(place)

    def refuses_a_model_call(self, place: Place) -> str | None:
        if place.model_calls >= self.attempts:
            return f"a model has used its {self.attempts} attempts"
        if place.cost >= self.cost:
            return f"a model has used its cost of {self.cost}"
        return None

    def is_overspent(self, place: Place) -> str | None:
        if place.cost > self.cost:
            return f"a model spent {place.cost}, and its cost is {self.cost}"
        return None
