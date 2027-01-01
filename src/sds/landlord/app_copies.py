"""What an application that runs the landlord's image takes over from the one that Coolify builds
(`move_build`): its settings, in the hosting's own keys, and its variables, each with its flags.
`coolify_copies` reads them from Coolify's replies.

A variable's value may be a secret, and so may what a health check runs, so neither is ever shown:
not in a repr, a log line, or a reason (rule 23)."""

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AppCopy:
    """`settings` is what the new application is given, as the old one has it. `would_lose` names
    each setting of the old one's that it wouldn't have, and `port` is the one the proxy reaches the
    application at."""

    settings: Mapping[str, object] = field(repr=False)
    would_lose: tuple[str, ...]
    port: int


@dataclass(frozen=True)
class Variable:
    """One variable: its value as it was given, which may name another; the value its container
    gets; its flags and comment, in the hosting's own keys; and whether the hosting hides its value,
    which is then empty here."""

    name: str
    value: str = field(repr=False)
    resolved: str = field(repr=False)
    flags: Mapping[str, object]
    is_hidden: bool = False

    @property
    def is_for_the_build(self) -> bool:
        return self.flags["is_buildtime"] is True

    @property
    def is_for_the_build_alone(self) -> bool:
        return self.flags["is_runtime"] is False


def differing(given: tuple[Variable, ...], found: tuple[Variable, ...]) -> list[str]:
    """The names of the variables of `given` that `found` doesn't have just so."""
    has = {each.name: each for each in found}
    return sorted(e.name for e in given if e.is_hidden or has.get(e.name) != e)
