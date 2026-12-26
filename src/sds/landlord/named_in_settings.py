"""Which of an app's own settings name something it couldn't reach once it's on its client's
network, where the firewall lets it reach public addresses and that network alone. A setting is
given by its name, never its value (rule 23), and one that can't be told is given too.

- One that names this server's own public names: the server answers for them, so the firewall
  refuses the call. An email address is no call, so a setting that's just one is left.
- One that has a private host anywhere in it, whatever stands around it: another container's name, a
  private address, or Docker's name for the server. A word that's the same as such a name is taken
  for it, since the two can't be told apart; only an address's scheme isn't.
"""

import re
from collections.abc import Collection, Mapping
from ipaddress import AddressValueError, IPv4Address
from typing import Final

EMAIL: Final = re.compile(r"(?:[^<>@]*<)?[^\s<>@:/]+@[A-Za-z0-9.-]+>?")
# What may not stand beside a name, or it's a part of a longer one.
BEFORE: Final = r"(?<![A-Za-z0-9_.-])"
AFTER: Final = r"(?![A-Za-z0-9_-]|\.[A-Za-z0-9])"
AN_ADDRESS: Final = re.compile(rf"{BEFORE}[0-9]{{1,3}}(?:\.[0-9]{{1,3}}){{3}}{AFTER}")
THE_SERVER: Final = frozenset({"host.docker.internal", "gateway.docker.internal"})


def naming_public(values: Mapping[str, str], names: Collection[str]) -> list[str]:
    """The settings that name one of the public `names`."""
    if not names:
        return []
    named = _any_of(names)
    return sorted(
        setting
        for setting, value in values.items()
        if named.search(value) and EMAIL.fullmatch(value.strip()) is None
    )


def naming_private(values: Mapping[str, str], names: Collection[str]) -> list[str]:
    """The settings that have one of the containers' `names`, or a private address, in them."""
    named = _any_of({*names, *THE_SERVER}, unless="://")
    return sorted(
        setting
        for setting, value in values.items()
        if named.search(value) or any(map(_is_private, AN_ADDRESS.findall(value)))
    )


def _any_of(names: Collection[str], unless: str = "") -> re.Pattern[str]:
    """Any of `names`, whole, but with `unless` right after it."""
    each = "|".join(re.escape(name) for name in sorted(names))
    but = f"(?!{re.escape(unless)})" if unless else ""
    return re.compile(rf"{BEFORE}(?:{each}){AFTER}{but}", re.IGNORECASE)


def _is_private(host: str) -> bool:
    try:
        address = IPv4Address(host)
    except AddressValueError:
        # Not swallowed: a name is no address, which False says.
        return False
    # Its own container's addresses, and the one that means all of them, stay as they are.
    itself = address.is_loopback or address.is_unspecified
    return not address.is_global and not itself
