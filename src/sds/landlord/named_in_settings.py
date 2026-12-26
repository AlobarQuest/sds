"""Which of an app's own settings name something it couldn't reach once it's on its client's
network, where the firewall lets it reach public addresses and that network alone. A setting is
given by its name, never its value (rule 23), and one that can't be told is given too.

- One that names this server's own public names: the server answers for them, so the firewall
  refuses the call. An email address is no call, so a setting that's just one is left.
- One that has a private host where an address has its host: another container's name, a private
  address, or Docker's name for the server.
"""

import re
from collections.abc import Collection, Mapping
from ipaddress import AddressValueError, IPv4Address
from typing import Final

EMAIL: Final = re.compile(r"(?:[^<>@]*<)?[^\s<>@:/]+@[A-Za-z0-9.-]+>?")
# What stands where an address, or a list of them, has a host.
A_HOST: Final = re.compile(
    r"(?:^|//|[@,;=\s])([A-Za-z0-9_][A-Za-z0-9_.-]*)(?=$|[:/?#,;\s])", re.MULTILINE
)
THE_SERVER: Final = frozenset({"host.docker.internal", "gateway.docker.internal"})


def naming_public(values: Mapping[str, str], names: Collection[str]) -> list[str]:
    """The settings that name one of the public `names`."""
    if not names:
        return []
    each = "|".join(re.escape(name) for name in sorted(names))
    before, after = r"(?<![A-Za-z0-9_.-])", r"(?![A-Za-z0-9_-]|\.[A-Za-z0-9])"
    named = re.compile(rf"{before}(?:{each}){after}", re.IGNORECASE)
    return sorted(
        setting
        for setting, value in values.items()
        if named.search(value) and EMAIL.fullmatch(value.strip()) is None
    )


def naming_private(values: Mapping[str, str], names: Collection[str]) -> list[str]:
    """The settings that have one of the containers' `names`, or a private address, as a host."""
    known = {name.lower() for name in names} | THE_SERVER
    return sorted(
        setting
        for setting, value in values.items()
        if any(host.lower() in known or _is_private(host) for host in A_HOST.findall(value))
    )


def _is_private(host: str) -> bool:
    try:
        address = IPv4Address(host)
    except AddressValueError:
        # Not swallowed: a name is no address, which False says.
        return False
    # Its own container's addresses, and the one that means all of them, stay as they are.
    itself = address.is_loopback or address.is_unspecified
    return not address.is_global and not itself
