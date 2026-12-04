"""What Decide reads to learn whether something covers work that came in because something happened:
the member a proposal version names, and what's known of it, by the client's and member's names.
"""

from dataclasses import dataclass
from typing import Protocol

from sds.members_and_directives.coverage import Known, Unread
from sds.members_and_directives.people import Member


class ReadsWhatsKnown(Protocol):
    def read(self, client: str, member: str) -> tuple[Member, Known] | Unread:
        """The member with these names, and what's known of it. `Unread`: it can't be read whole."""
        ...


@dataclass(frozen=True)
class NothingStored:
    """Nothing stores directives yet, so what's known of a member can't be read."""

    def read(self, client: str, member: str) -> Unread:
        return Unread("no directives are stored")
