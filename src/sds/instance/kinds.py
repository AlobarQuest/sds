"""The kinds of setting an area can declare. Each says how a value narrows what the code allows.

No kind holds free text, so nothing here can hold a secret's value.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from sds.instance.setting_names import is_a_name

# How a file says "none" for a number. TOML has no value for it.
NONE = "none"


class DeclarationRefusedError(Exception):
    """A declaration that can't be used. It's a mistake in the code."""


class WrongTypeError(Exception):
    """A value isn't of the setting's type. The message never holds the value."""


@dataclass(frozen=True, kw_only=True)
class Setting[Value](ABC):
    """A declared setting: its name and what it means. A kind adds the limit the code allows."""

    name: str
    meaning: str

    def __post_init__(self) -> None:
        if not is_a_name(self.name):
            raise DeclarationRefusedError("a setting's name isn't lowercase words and underscores")
        if type(self.meaning) is not str or not self.meaning.strip():
            raise DeclarationRefusedError(f"{self.name}: it doesn't say what it means")
        if problem := self._declaration_problem():
            raise DeclarationRefusedError(f"{self.name}: {problem}")

    @abstractmethod
    def _declaration_problem(self) -> str | None:
        """Why the limit doesn't say how a value narrows, or None."""

    @abstractmethod
    def typed(self, value: object) -> Value:
        """The value in this setting's own type, from what a file or the record holds."""

    @abstractmethod
    def allows(self, value: Value) -> bool: ...

    @property
    @abstractmethod
    def limit(self) -> str:
        """What the code allows, in words."""


@dataclass(frozen=True, kw_only=True)
class _Range[Value](Setting[Value]):
    """A number between two ends. Zero is accepted where the declaration says so, and only there."""

    lowest: int
    highest: int
    zero_allowed: bool

    def _declaration_problem(self) -> str | None:
        if type(self.lowest) is not int or type(self.highest) is not int:
            return "it doesn't say its lowest and highest value as whole numbers"
        if self.lowest > self.highest:
            return "its lowest value is above its highest"
        if type(self.zero_allowed) is not bool:
            return "it doesn't say whether zero is allowed"
        if self.lowest <= 0 <= self.highest and not self.zero_allowed:
            return "its limits hold zero, and it doesn't say that zero is allowed"
        return None

    def _allows_number(self, value: int) -> bool:
        if value == 0:
            return self.zero_allowed
        return self.lowest <= value <= self.highest

    @property
    def limit(self) -> str:
        zero = ", or zero" if self.zero_allowed else ""
        return f"from {self.lowest} to {self.highest}{zero}"


@dataclass(frozen=True, kw_only=True)
class WholeNumber(_Range[int]):
    def typed(self, value: object) -> int:
        if type(value) is not int:
            raise WrongTypeError("it isn't a whole number")
        return value

    def allows(self, value: int) -> bool:
        return self._allows_number(value)


@dataclass(frozen=True, kw_only=True)
class WholeNumberOrNone(_Range[int | None]):
    """A number that can be none. A file says so with the text `none`."""

    def typed(self, value: object) -> int | None:
        if type(value) is str and value == NONE:
            return None
        if type(value) is not int:
            raise WrongTypeError(f"it isn't a whole number or the text {NONE}")
        return value

    def allows(self, value: int | None) -> bool:
        return value is None or self._allows_number(value)

    @property
    def limit(self) -> str:
        return f"{super().limit}, or {NONE}"


@dataclass(frozen=True, kw_only=True)
class Members(Setting[frozenset[str]]):
    """Some of the members the code allows. A file says so with a list, which is empty for none."""

    allowed: frozenset[str]
    none_allowed: bool

    def _declaration_problem(self) -> str | None:
        if not _is_members(self.allowed) or not all(member.strip() for member in self.allowed):
            return "it doesn't say which members are allowed"
        if type(self.none_allowed) is not bool:
            return "it doesn't say whether none is allowed"
        return None

    def typed(self, value: object) -> frozenset[str]:
        if type(value) is not list or not all(type(member) is str for member in value):
            raise WrongTypeError("it isn't a list of text")
        members = frozenset(value)
        if len(members) != len(value):
            raise WrongTypeError("it isn't a list that has each member once")
        return members

    def allows(self, value: frozenset[str]) -> bool:
        if not value:
            return self.none_allowed
        return value <= self.allowed

    @property
    def limit(self) -> str:
        least = "none or more" if self.none_allowed else "one or more"
        return f"{least} of {', '.join(sorted(self.allowed))}"


@dataclass(frozen=True, kw_only=True)
class Switch(Setting[bool]):
    """True leaves what the code allows, and false turns it off. It can't turn anything on."""

    def _declaration_problem(self) -> None:
        return None

    def typed(self, value: object) -> bool:
        if type(value) is not bool:
            raise WrongTypeError("it isn't true or false")
        return value

    def allows(self, value: bool) -> bool:
        return True

    @property
    def limit(self) -> str:
        return "true or false"


@dataclass(frozen=True, kw_only=True)
class SecretName(Setting[str]):
    """Which secret to ask the store for: one of the names the code allows, and never its value."""

    allowed: frozenset[str]

    def _declaration_problem(self) -> str | None:
        if not _is_members(self.allowed) or not all(is_a_name(name) for name in self.allowed):
            return "it doesn't say which secrets it can name, in lowercase words and underscores"
        return None

    def typed(self, value: object) -> str:
        if type(value) is not str:
            raise WrongTypeError("it isn't a secret's name")
        return value

    def allows(self, value: str) -> bool:
        return value in self.allowed

    @property
    def limit(self) -> str:
        return f"one of {', '.join(sorted(self.allowed))}"


def _is_members(allowed: object) -> bool:
    if type(allowed) is not frozenset or not allowed:
        return False
    return all(type(member) is str for member in allowed)


KINDS = (WholeNumber, WholeNumberOrNone, Members, Switch, SecretName)
