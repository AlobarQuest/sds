"""How Intake's doors read the client's members: a `Portfolio` read whole, or `Unread` with why."""

from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Member, Portfolio
from sds.record.member_entries import MemberName


class CantReadMembers(Exception):
    """The client's members aren't read whole. The message is the reason, and holds no secret."""


def members_in(members: object) -> frozenset[MemberName]:
    """The client's members by name, or `CantReadMembers` with the reason."""
    if isinstance(members, Unread):
        raise CantReadMembers(f"the client's members can't be read: {members.reason}")
    if type(members) is not Portfolio:
        kind = type(members).__name__
        raise CantReadMembers(f"the client's members are a {kind}, not a portfolio")
    listed = getattr(members, "members", None)
    if type(listed) is not frozenset or not all(type(each) is Member for each in listed):
        raise CantReadMembers("the client's members hold something that isn't a member")
    return frozenset(MemberName.of(each) for each in listed)
