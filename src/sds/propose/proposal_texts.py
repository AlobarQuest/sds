"""What the reporting module declares for the proposal version of work a fact starts (D-120).

For each pair of a kind of fact and a kind of change, named by their names, SDS's code declares the
restatement, what would change, and what the client will see, as text with named places for the
fact's values, and a mechanical function from the fact's values to what the change may touch. Only
the kind of fact names the values, so the text is declared for the pair, not for the kind of change.

A place is written `$name` or `${name}`, as `string.Template` reads it, and is filled only by
`string.Template.substitute`. A place can name a value and nothing else: text that `str.format`
would read an attribute or an index from, such as `{values.__class__}`, is text like any other,
and a place that names more than a value, such as `${values.x}`, is refused when declared.

For a dependency update, the text can also declare which three of the fact's values hold the
dependency's name, its old version, and its new version, so the version holds them (D-123). By
default it declares none, and the version holds no dependency. For house rule 7's patch, it can also
declare which two values hold the advisories' ids, written as one text split by `IDS_SPLIT`, and
the range they make vulnerable, so the version holds the advisory (house rule 7). By default it
declares none.

A text can also declare another text for what the client will see, with the test on the fact's
values that chooses it (`Instead`), for values that change what the client should expect.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from string import Template

from sds.members_and_directives.declared import require_a_name
from sds.propose.what_it_may_touch import ItemKind

type MayTouch = Callable[[Mapping[str, str]], tuple[tuple[ItemKind, str], ...]]
TEXTS = ("restatement", "what_would_change", "what_the_client_sees")
IDS_SPLIT = ", "


@dataclass(frozen=True, kw_only=True)
class DependencyValues:
    """The names of the three of a fact's values that hold a dependency's name, its old version,
    and its new version."""

    name: str
    old: str
    new: str

    def __post_init__(self) -> None:
        for which in ("name", "old", "new"):
            require_a_name(f"a dependency's {which} value", getattr(self, which))
        if len({self.name, self.old, self.new}) != 3:
            raise ValueError("a dependency's values: the declaration names one value twice")


@dataclass(frozen=True, kw_only=True)
class AdvisoryValues:
    """The names of the two of a fact's values that hold an advisory's ids and its range."""

    ids: str
    vulnerable: str

    def __post_init__(self) -> None:
        for which in ("ids", "vulnerable"):
            require_a_name(f"an advisory's {which} value", getattr(self, which))
        if self.ids == self.vulnerable:
            raise ValueError("an advisory's values: the declaration names one value twice")


@dataclass(frozen=True, kw_only=True)
class Instead:
    """What the client will see, in place of a proposal text's own, when `when` says the fact's
    values are the ones it's for."""

    when: Callable[[Mapping[str, str]], bool] = field(compare=False, repr=False)
    what_the_client_sees: str

    def __post_init__(self) -> None:
        if not callable(self.when):
            raise ValueError("another text has a function that says when it's the one")
        _check_places("what the client sees", self.what_the_client_sees)


@dataclass(frozen=True)
class ProposalText:
    """`fact` names a kind of fact, and `change` a kind of change. `may_touch` reads the fact's
    values, by name, and gives the entries of what the change may touch. `dependency`, when given,
    names the values that hold the dependency a dependency update moves. `instead`, when given, says
    when another text is what the client will see."""

    fact: str
    change: str
    restatement: str
    what_would_change: str
    what_the_client_sees: str
    may_touch: MayTouch = field(compare=False, repr=False)
    dependency: DependencyValues | None = None
    advisory: AdvisoryValues | None = None
    instead: Instead | None = None

    def __post_init__(self) -> None:
        require_a_name("a proposal text's kind of fact", self.fact)
        require_a_name("a proposal text's kind of change", self.change)
        for name in TEXTS:
            _check_places(name.replace("_", " "), getattr(self, name))
        if not callable(self.may_touch):
            raise ValueError("a proposal text has a function for what it may touch")
        if self.dependency is not None and type(self.dependency) is not DependencyValues:
            raise ValueError("a proposal text's dependency isn't a declaration of its values")
        if self.advisory is not None and type(self.advisory) is not AdvisoryValues:
            raise ValueError("a proposal text's advisory isn't a declaration of its values")
        if self.instead is not None and type(self.instead) is not Instead:
            raise ValueError("a proposal text's other text isn't a declaration of it")

    def filled(self, values: Mapping[str, str]) -> dict[str, str]:
        """Each text, with the values in its places. A place with no value raises `KeyError`."""
        texts = {name: getattr(self, name) for name in TEXTS}
        if self.instead is not None and self.instead.when(values):
            texts["what_the_client_sees"] = self.instead.what_the_client_sees
        return {name: Template(text).substitute(values) for name, text in texts.items()}


def _check_places(what: str, text: object) -> None:
    if type(text) is not str or not text.strip():
        raise ValueError(f"a proposal text's {what} is blank")
    if not Template(text).is_valid():
        raise ValueError(f"a proposal text's {what} has a place that isn't a name")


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
