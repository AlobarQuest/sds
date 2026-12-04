"""What the reporting module declares for the proposal version of work a fact starts (D-120).

For each pair of a kind of fact and a kind of change, named by their names, SDS's code declares the
restatement, what would change, and what the client will see, as text with named places for the
fact's values, and a mechanical function from the fact's values to what the change may touch. Only
the kind of fact names the values, so the text is declared for the pair, not for the kind of change.

A place is written `$name` or `${name}`, as `string.Template` reads it, and is filled only by
`string.Template.substitute`. A place can name a value and nothing else: text that `str.format`
would read an attribute or an index from, such as `{values.__class__}`, is text like any other,
and a place that names more than a value, such as `${values.x}`, is refused when declared.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from string import Template

from sds.members_and_directives.declared import require_a_name
from sds.propose.what_it_may_touch import ItemKind

type MayTouch = Callable[[Mapping[str, str]], tuple[tuple[ItemKind, str], ...]]
TEXTS = ("restatement", "what_would_change", "what_the_client_sees")


@dataclass(frozen=True)
class ProposalText:
    """`fact` names a kind of fact, and `change` a kind of change. `may_touch` reads the fact's
    values, by name, and gives the entries of what the change may touch."""

    fact: str
    change: str
    restatement: str
    what_would_change: str
    what_the_client_sees: str
    may_touch: MayTouch = field(compare=False, repr=False)

    def __post_init__(self) -> None:
        require_a_name("a proposal text's kind of fact", self.fact)
        require_a_name("a proposal text's kind of change", self.change)
        for name in TEXTS:
            text = getattr(self, name)
            if type(text) is not str or not text.strip():
                raise ValueError(f"a proposal text's {name.replace('_', ' ')} is blank")
            if not Template(text).is_valid():
                raise ValueError(
                    f"a proposal text's {name.replace('_', ' ')} has a place that isn't a name"
                )
        if not callable(self.may_touch):
            raise ValueError("a proposal text has a function for what it may touch")

    def filled(self, values: Mapping[str, str]) -> dict[str, str]:
        """Each text, with the values in its places. A place with no value raises `KeyError`."""
        return {name: Template(getattr(self, name)).substitute(values) for name in TEXTS}


class ProposalTexts:
    """The declared texts, each pair of a kind of fact and a kind of change declared once."""

    def __init__(self, declared: Iterable[ProposalText]) -> None:
        self._by_pair: dict[tuple[str, str], ProposalText] = {}
        for each in declared:
            if type(each) is not ProposalText:
                raise ValueError(f"a proposal text is a {type(each).__name__}")
            pair = (each.fact, each.change)
            if pair in self._by_pair:
                raise ValueError(
                    f"a proposal text for {each.fact!r} and {each.change!r} is declared twice"
                )
            self._by_pair[pair] = each

    def for_pair(self, fact: str, change: str) -> ProposalText | None:
        return self._by_pair.get((fact, change))
