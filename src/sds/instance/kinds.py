"""The kinds of setting an area can declare. Each says how a value narrows what the code allows.

No kind holds free text, and none is a secret's home: `SecretName` names a secret, and its value
comes from the store. Four kinds hold text of a form the code fixes: `HttpsAddress`, one https
address; `PrivateName`, the container's name of a host with no public address; `BoundedName`, one
name of a few listed characters, such as a login a login service gives; and `BitwardenId`, one UUID
in lowercase hex, the form of every ID Bitwarden gives. What they're declared for is a host, a
path, or an identifier, which the model calls settings, not secrets; a login service shows each of
the first two to anyone, in what it publishes or in every token it signs, and a Bitwarden ID names
where a secret is kept, never its value. Each refuses a value with one of the secret shapes in
`sds.checks.secret_shapes`: `BitwardenId` by its form alone, since every shape needs a character a
UUID in lowercase hex doesn't hold. No refusal repeats a value. A secret with no listed shape, such
as random letters and digits, can't be told from a name by its form, and fits a `BoundedName`.
"""

import re
from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from sds.checks.secret_shapes import kinds_in
from sds.identity_and_secrets.address_characters import (
    HTTPS_SCHEME,
    QUERY_OR_FRAGMENT,
    holds_only_address_characters,
    starts_with_https_scheme,
)
from sds.identity_and_secrets.private_hosts import is_a_private_name
from sds.identity_and_secrets.uuids import UUID_HEX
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

    @property
    def when_missing(self) -> Value | None:
        """The value of a setting the file leaves out, or None for one an instance doesn't start
        without. Only a kind that can hold a default gives one."""
        return None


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
    """A number. One with a `default` may be left out of the file, and then has that value."""

    default: int | None = None

    def _declaration_problem(self) -> str | None:
        if problem := super()._declaration_problem():
            return problem
        if self.default is None:
            return None
        if type(self.default) is not int or not self.allows(self.default):
            return "its default is outside what it allows"
        return None

    @property
    def when_missing(self) -> int | None:
        return self.default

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
class Choices(Setting[frozenset[str]]):
    """Some of the choices the code allows. A file says so with a list, which is empty for none."""

    allowed: frozenset[str]
    none_allowed: bool

    def _declaration_problem(self) -> str | None:
        if not _is_texts(self.allowed) or not all(choice.strip() for choice in self.allowed):
            return "it doesn't say which choices are allowed"
        if type(self.none_allowed) is not bool:
            return "it doesn't say whether none is allowed"
        return None

    def typed(self, value: object) -> frozenset[str]:
        if type(value) is not list or not all(type(choice) is str for choice in value):
            raise WrongTypeError("it isn't a list of text")
        choices = frozenset(value)
        if len(choices) != len(value):
            raise WrongTypeError("it isn't a list that has each choice once")
        return choices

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
        if not _is_texts(self.allowed) or not all(is_a_name(name) for name in self.allowed):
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


# The longest https address a setting can hold. Browsers and servers commonly accept this many.
LONGEST_ADDRESS: Final = 2048
# A query, a fragment, or a bracketed host: none is in an address a setting holds.
_LEFT_OUT: Final = QUERY_OR_FRAGMENT | frozenset("[]")


@dataclass(frozen=True, kw_only=True)
class HttpsAddress(Setting[str]):
    """One https address. The code allows any of the form `limit` says, and a setting names one.

    The host's form and what a path must be are for the code that uses the address to say. One
    that's `optional` may be left out of the file, and is then the empty text, which no file can
    give.
    """

    optional: bool = False

    def _declaration_problem(self) -> str | None:
        return None if type(self.optional) is bool else "it doesn't say whether it's optional"

    @property
    def when_missing(self) -> str | None:
        return "" if self.optional else None

    def typed(self, value: object) -> str:
        if type(value) is not str:
            raise WrongTypeError("it isn't an https:// address as text")
        return value

    def allows(self, value: str) -> bool:
        if len(value) > LONGEST_ADDRESS or not holds_only_address_characters(value):
            return False
        if not starts_with_https_scheme(value) or _LEFT_OUT & set(value) or kinds_in(value):
            return False
        # No "@" in the host is no user, and no ":" is no port.
        host, _path = host_and_path(value)
        return bool(host) and not {"@", ":"} & set(host)

    @property
    def limit(self) -> str:
        return (
            f"an https:// address of at most {LONGEST_ADDRESS} characters, with a host, and no"
            " user, port, query, fragment, bracket, space, control character, non-ASCII"
            " character, or secret's shape"
        )


def host_and_path(address: str) -> tuple[str, str]:
    """The host and the path of an https address with no query or fragment, as `HttpsAddress`
    allows: the host is what runs from `https://` to the first "/", and the path is the rest."""
    host, slash, path = address.removeprefix(HTTPS_SCHEME).partition("/")
    return host, slash + path


@dataclass(frozen=True, kw_only=True)
class PrivateName(Setting[str]):
    """The container's name of one of the two private hosts (`private_hosts`), which is called over
    plain HTTP. The code fixes its port, and no public name or address fits."""

    def _declaration_problem(self) -> None:
        return None

    def typed(self, value: object) -> str:
        if type(value) is not str:
            raise WrongTypeError("it isn't a container's name as text")
        return value

    def allows(self, value: str) -> bool:
        return is_a_private_name(value) and not kinds_in(value)

    @property
    def limit(self) -> str:
        return (
            "a container's name: from 1 to 63 lowercase letters, digits, and hyphens, starting with"
            " a letter and not ending with a hyphen, with no dot, port, scheme, or secret's shape"
        )


# The longest name a setting can hold. A login service the instance uses, Alobar ID (Authentik),
# gives a client ID of up to 255 characters, and an email of up to 254.
LONGEST_NAME: Final = 255
# What Authentik gives as a token's subject or audience: a hex SHA-256, a number, a UUID, a client
# ID of letters and digits, or an ASCII username or email. A name of other characters doesn't fit.
NAME_CHARACTERS: Final = "ASCII letters, digits, and . _ - @ +"
_NAME: Final = re.compile(r"[A-Za-z0-9._@+-]+")


@dataclass(frozen=True, kw_only=True)
class BoundedName(Setting[str]):
    """One name, of the characters `NAME_CHARACTERS` lists, no longer than the declaration says."""

    longest: int

    def _declaration_problem(self) -> str | None:
        if type(self.longest) is not int or not 1 <= self.longest <= LONGEST_NAME:
            return f"it doesn't say its longest, as a whole number from 1 to {LONGEST_NAME}"
        return None

    def typed(self, value: object) -> str:
        if type(value) is not str:
            raise WrongTypeError("it isn't a name as text")
        return value

    def allows(self, value: str) -> bool:
        if len(value) > self.longest or _NAME.fullmatch(value) is None:
            return False
        return not kinds_in(value)

    @property
    def limit(self) -> str:
        return f"from 1 to {self.longest} of {NAME_CHARACTERS}, with no secret's shape"


@dataclass(frozen=True, kw_only=True)
class Names(Setting[frozenset[str]]):
    """Some names, each as a `BoundedName` holds one, such as the client's members that a house
    rule is turned off for. A file says so with a list, which is empty for none. Each name it holds
    narrows: it turns something off, and never on."""

    longest: int

    def _declaration_problem(self) -> str | None:
        if type(self.longest) is not int or not 1 <= self.longest <= LONGEST_NAME:
            return f"it doesn't say its longest, as a whole number from 1 to {LONGEST_NAME}"
        return None

    def typed(self, value: object) -> frozenset[str]:
        if type(value) is not list or not all(type(name) is str for name in value):
            raise WrongTypeError("it isn't a list of names as text")
        names = frozenset(value)
        if len(names) != len(value):
            raise WrongTypeError("it isn't a list that has each name once")
        return names

    def allows(self, value: frozenset[str]) -> bool:
        return all(
            len(name) <= self.longest and _NAME.fullmatch(name) is not None and not kinds_in(name)
            for name in value
        )

    @property
    def limit(self) -> str:
        return (
            f"none or more names, each from 1 to {self.longest} of {NAME_CHARACTERS}, with no"
            " secret's shape"
        )


@dataclass(frozen=True, kw_only=True)
class NumbersByName(Setting[Mapping[str, int]]):
    """A whole number for each of some names, as a `Names` holds them, such as one member's own
    value in place of the instance's. A file says so with an inline table, which is empty for
    none. Each number is in the same range, which the code fixes, and zero is never one."""

    longest: int
    lowest: int
    highest: int

    def _declaration_problem(self) -> str | None:
        if type(self.longest) is not int or not 1 <= self.longest <= LONGEST_NAME:
            return f"it doesn't say its longest, as a whole number from 1 to {LONGEST_NAME}"
        if type(self.lowest) is not int or type(self.highest) is not int:
            return "it doesn't say its lowest and highest value as whole numbers"
        if not 0 < self.lowest <= self.highest:
            return "its lowest value isn't above zero and at most its highest"
        return None

    def typed(self, value: object) -> Mapping[str, int]:
        if type(value) is not dict:
            raise WrongTypeError("it isn't a table of names and whole numbers")
        if not all(type(name) is str and type(number) is int for name, number in value.items()):
            raise WrongTypeError("it isn't a table of names and whole numbers")
        return MappingProxyType(dict(value))

    def allows(self, value: Mapping[str, int]) -> bool:
        return all(
            len(name) <= self.longest
            and _NAME.fullmatch(name) is not None
            and not kinds_in(name)
            and self.lowest <= number <= self.highest
            for name, number in value.items()
        )

    @property
    def limit(self) -> str:
        return (
            f"none or more names, each from 1 to {self.longest} of {NAME_CHARACTERS}, with no"
            f" secret's shape, each with a whole number from {self.lowest} to {self.highest}"
        )


@dataclass(frozen=True, kw_only=True)
class BitwardenId(Setting[str]):
    """One Bitwarden ID, such as an organization's or a project's: a UUID in lowercase hex."""

    def _declaration_problem(self) -> None:
        return None

    def typed(self, value: object) -> str:
        if type(value) is not str:
            raise WrongTypeError("it isn't a Bitwarden ID as text")
        return value

    def allows(self, value: str) -> bool:
        return UUID_HEX.fullmatch(value) is not None

    @property
    def limit(self) -> str:
        return "a UUID in lowercase hex"


def _is_texts(allowed: object) -> bool:
    if type(allowed) is not frozenset or not allowed:
        return False
    return all(type(text) is str for text in allowed)


KINDS = (
    WholeNumber,
    WholeNumberOrNone,
    Choices,
    Switch,
    SecretName,
    HttpsAddress,
    PrivateName,
    BoundedName,
    Names,
    NumbersByName,
    BitwardenId,
)
