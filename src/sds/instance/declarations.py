"""Every setting the areas declare, together. A name is declared once."""

from collections import Counter
from collections.abc import Iterable
from typing import Any

from sds.instance.kinds import KINDS, DeclarationRefusedError, Setting


class Declarations:
    """What each area declares is passed in. Nothing is declared by importing it."""

    def __init__(self, declared: Iterable[Setting[Any]]) -> None:
        self._settings = tuple(declared)
        # The exact kind: a subclass could change how a value narrows.
        unknown = [type(d).__name__ for d in self._settings if type(d) not in KINDS]
        if unknown:
            raise DeclarationRefusedError(f"not a kind of setting: {', '.join(unknown)}")
        counts = Counter(setting.name for setting in self._settings)
        problems = [f"{name}: it's declared more than once" for name, n in counts.items() if n > 1]
        if problems:
            raise DeclarationRefusedError("; ".join(problems))

    @property
    def settings(self) -> tuple[Setting[Any], ...]:
        return self._settings

    @property
    def names(self) -> frozenset[str]:
        return frozenset(setting.name for setting in self._settings)
