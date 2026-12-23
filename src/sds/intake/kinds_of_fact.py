"""A kind of reported fact, which SDS's code declares, and what its rule says of one fact.

A reported fact starts work only when its kind names a kind of change (HQ decisions D-118 and
D-120). The module that reported the fact says the kind, by its kind of fact's rule: a mechanical
rule from the fact's values, such as comparing two version numbers. A model never says it (rule 22).

The rule has three outcomes: a declared kind of change, none, or can't tell. Can't tell is never
taken as none.

`KINDS_OF_FACT` declares SDS's kinds. `NPM_NEWER_VERSION` is a newer release of a member's npm
dependency than its lock file locks: its rule compares the two versions' major numbers (D-122).
`NPM_KNOWN_VULNERABILITY` is a known vulnerability in a member's npm dependency, from the registry's
advisory data: the installed version, the advisories' ids, the range they make vulnerable, and the
lowest published version outside it, or `NO_NEW_VERSION` when none is. Its rule gives a security
patch, which house rule 7 covers, when the range holds the installed version and the fix is outside
it, and none when the range doesn't hold it (house rule 7). `APP_DOWN` is a member's app that's down
and to be restarted, whose rule gives a restart (house rule 4). `BACKUP_DUE` is a member's backup
that's due, whose one value names its databases, each by the landlord's name, joined by
`DATABASES_SPLIT` (`databases_value`, read back by `databases_in`); its rule gives a backup (house
rule 5).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from sds.members_and_directives.declared import Declared, require_a_name
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.kinds_of_change import (
    BACKUP,
    RESTART,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)
from sds.propose.dependency import NO_NEW_VERSION
from sds.verify.major_version import is_a_full_version, is_later, release_numbers
from sds.verify.vulnerable_range import read_range

type Values = tuple[tuple[str, str], ...]
type Rule = Callable[[Mapping[str, str]], KindOfChange | None]


class CantTellError(Exception):
    """The rule can't say. Its message names at most a type: never a value, nor what it gave."""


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


def _newer_release(values: Mapping[str, str]) -> KindOfChange | None:
    """Within its major version, or to a new one, when the latest is later than the locked; None
    when it isn't. A version that isn't SemVer raises, which the caller takes as can't tell."""
    locked, latest = values["locked"], values["latest"]
    if not is_later(locked, latest):
        return None
    same = release_numbers(locked, "old")[0] == release_numbers(latest, "new")[0]
    return WITHIN_ITS_MAJOR_VERSION if same else TO_A_NEW_MAJOR_VERSION


def _known_vulnerability(values: Mapping[str, str]) -> KindOfChange | None:
    """A security patch when the range holds the installed version; None when it doesn't. A range
    or a version that can't be read, or a fix the range holds, raises, which the caller takes as
    can't tell."""
    vulnerable = read_range(values["vulnerable"])
    fixed = values["fixed"]
    if fixed != NO_NEW_VERSION and (not is_a_full_version(fixed) or vulnerable.holds(fixed)):
        raise ValueError("the fix isn't a version outside the vulnerable range")
    return SECURITY_PATCH if vulnerable.holds(values["installed"]) else None


NPM_NEWER_VERSION = KindOfFact(
    "a newer release of an npm dependency", ("dependency", "locked", "latest"), _newer_release
)
NPM_KNOWN_VULNERABILITY = KindOfFact(
    "a known vulnerability in an npm dependency",
    ("dependency", "installed", "advisories", "vulnerable", "fixed"),
    _known_vulnerability,
)


def _app_down(values: Mapping[str, str]) -> KindOfChange:
    """A restart, whatever the app's name: the lane reports only an app that's down by accident."""
    return RESTART


APP_DOWN = KindOfFact("a member's app down", ("app",), _app_down)

# The one value of a backup that's due: its databases' names, which never hold it, joined by it.
DATABASES: Final = "databases"
DATABASES_SPLIT: Final = ", "


def databases_value(names: tuple[str, ...]) -> str:
    return DATABASES_SPLIT.join(names)


def databases_in(values: Mapping[str, str]) -> tuple[str, ...]:
    return tuple(values[DATABASES].split(DATABASES_SPLIT))


def _backup_due(values: Mapping[str, str]) -> KindOfChange:
    """A backup, whatever the databases: the lane reports only a member whose backup is due."""
    return BACKUP


BACKUP_DUE = KindOfFact("a member's backup due", (DATABASES,), _backup_due)
KINDS_OF_FACT: Declared[KindOfFact] = Declared(
    "kind of fact", [NPM_NEWER_VERSION, NPM_KNOWN_VULNERABILITY, APP_DOWN, BACKUP_DUE]
)
