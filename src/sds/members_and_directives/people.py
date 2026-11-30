"""Clients, their members, and a client's portfolio."""

from collections.abc import Iterable
from dataclasses import dataclass

from sds.members_and_directives.declared import require_a_name


@dataclass(frozen=True)
class Client:
    """One person, with one identification method. The method is held as given, unread here."""

    name: str
    identification: str

    def __post_init__(self) -> None:
        require_a_name("a client", self.name)
        if not isinstance(self.identification, str) or not self.identification.strip():
            raise ValueError("a client has one identification method")


@dataclass(frozen=True)
class Member:
    """A project or repository SDS manages. It belongs to one client."""

    name: str
    client: Client

    def __post_init__(self) -> None:
        require_a_name("a member", self.name)
        if not isinstance(self.client, Client):
            raise ValueError("a member belongs to a client")


class Portfolio:
    """All of one client's members together. Another client's member is refused."""

    def __init__(self, client: Client, members: Iterable[Member]) -> None:
        if not isinstance(client, Client):
            raise ValueError("a portfolio belongs to a client")
        given = list(members)
        for member in given:
            if not isinstance(member, Member):
                raise ValueError("a portfolio holds only members")
            if member.client != client:
                raise ValueError(f"{member.name} is another client's member")
        self.client = client
        self.members = frozenset(given)
