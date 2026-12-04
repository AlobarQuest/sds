"""A kind of reported fact, which SDS's code declares, and what its rule says of one fact.

A reported fact starts work only when its kind names a kind of change (HQ decisions D-118 and
D-120). The module that reported the fact says the kind, by its kind of fact's rule: a mechanical
rule from the fact's values, such as comparing two version numbers. A model never says it (rule 22).

The rule has three outcomes: a declared kind of change, none, or can't tell. Can't tell is never
taken as none.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from sds.members_and_directives.declared import Declared, require_a_name
from sds.members_and_directives.directives import KindOfChange

type Values = tuple[tuple[str, str], ...]
type Rule = Callable[[Mapping[str, str]], KindOfChange | None]


class CantTellError(Exception):
    """The rule can't say. The message names at most a type, never a value nor what the rule gave."""


@dataclass(frozen=True)
class KindOfFact:
    """Code declares each kind, in a `Declared` list, as it does a `KindOfChange`.

    `values` names the values a fact of this kind holds, each once. `rule` reads them, by name, and
    gives a `KindOfChange` or None.
    """

    name: str
    values: tuple[str, ...]
    rule: Rule = field(compare=False, repr=False)

    def __post_init__(self) -> None:
        require_a_name("a kind of fact", self.name)
        if type(self.values) is not tuple:
            raise ValueError("a kind of fact's values are a tuple of their names")
        for name in self.values:
            require_a_name("a kind of fact's value", name)
        if len(set(self.values)) != len(self.values):
            raise ValueError("a kind of fact names each of its values once")
        if not callable(self.rule):
            raise ValueError("a kind of fact has a rule")


def kind_of_change(
    kind: KindOfFact, values: Values, changes: Declared[KindOfChange]
) -> KindOfChange | None:
    """The kind of change the rule gives for these values, or None; `CantTellError` when it can't.

    The rule raising, giving a kind of change that `changes` doesn't declare, or giving anything
    else is can't tell. No message repeats a value, nor what the rule gave.
    """
    try:
        said = kind.rule(MappingProxyType(dict(values)))
    except Exception as error:
        # Not swallowed: raised again as can't tell, naming the error's type. Not its text, which
        # can repeat a value.
        raise CantTellError(f"its rule raised {type(error).__name__}") from None
    if said is None:
        return None
    if type(said) is not KindOfChange:
        raise CantTellError(f"its rule gave a {type(said).__name__}, not a kind of change")
    try:
        return changes.named(said.name)
    except ValueError:
        # Not swallowed: raised again as can't tell. `named`'s message repeats the name.
        raise CantTellError("its rule gave a kind of change that isn't declared") from None
