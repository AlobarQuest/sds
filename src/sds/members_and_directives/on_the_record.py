"""The client's members and each member's parts, read from the member's record (D-102).

`MembersOnTheRecord` is the one reader of what onboarding's entry and the client's entries hold. A
member is one whose record holds onboarding's entry. Its footprint, its databases among it, its
repository, and whether it names npm are those of the onboarding in force: the last one the client
approved and the Warden put in force (`sds.record.onboarding_in_force`), never one only proposed.
Which features are on for it are that onboarding's too: `feature` says so for one, its Release part
names those that are off, and its databases name those that aren't ready to be backed up.
Its directives, its version limits, and the house rules turned off for it are the newest change of
each (`sds.record.changes_in_force`); none set is a read that passed and found none. A house rule
covers what `HOUSE_RULE_KINDS` says it does, unless it's turned off for the member.

A record that can't be read, a member with no onboarding entry, and another client's member are
each couldn't check: `Unread` where the contract gives one, or `MemberUnreadError`, and never an
empty part. The members are read whole, as `Unread` says a part is: one member whose record can't
be read makes the list unread, never a shorter one. A reason names why by the error's type, never
its text, which can hold what a row held.
"""

from collections.abc import Callable, Sequence
from dataclasses import replace

from sds.instance.member_stations import MemberRepository
from sds.members_and_directives.coverage import Known, Unread
from sds.members_and_directives.feature_in_force import FeatureInForce, FeatureIs
from sds.members_and_directives.footprint import Databases, Deploys, MakePart, ReleasePart
from sds.members_and_directives.house_rules import TurnedOff
from sds.members_and_directives.kinds_of_change import HOUSE_RULE_KINDS
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.members_and_directives.readiness import ReadyFor
from sds.members_and_directives.version_limits import VersionLimit
from sds.record.changes_in_force import directives_on, limits_set, rules_turned_off
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.member_parts import Onboarded
from sds.record.member_record import MemberList, MemberRecord
from sds.record.onboarding_in_force import InForce, in_force


class MemberUnreadError(LookupError):
    """A member's part couldn't be read. The message says why and holds no row's text."""


class MembersOnTheRecord:
    """Meets the members' reader, `ReadsWhatsKnown`, `ReadsVersionLimits`, `ReadsReleaseParts`,
    `ReadsMakeParts`, `ReadsDatabases`, `ReadsRepositories`, and `NpmDependencies.npm_members`, for
    one client."""

    def __init__(
        self,
        record: MemberRecord,
        listed: MemberList,
        client: Client,
        deployed: Callable[[MemberName, str], bool],
    ) -> None:
        """`deployed` says whether Release ever deployed the member's app, by the landlord's name
        (`sds.release.deployed.deployed_before`)."""
        self._record = record
        self._listed_by = listed
        self._client = client
        self._deployed = deployed

    def members(self) -> Portfolio | Unread:
        try:
            listed = self._listed()
        except MemberUnreadError as error:
            # Not swallowed: the members are unread, with its reason.
            return Unread(str(error))
        return Portfolio(self._client, (Member(name.name, self._client) for name, _ in listed))

    def read(self, client: str, member: str) -> tuple[Member, Known] | Unread:
        try:
            if client != self._client.name:
                raise MemberUnreadError("the member is another client's")
            found, _, entries = self._onboarded(MemberName(client=client, name=member))
            directives = directives_on(entries, found)
            turned_off = tuple(TurnedOff(found, rule) for rule in rules_turned_off(entries))
        except (MemberUnreadError, ValueError) as error:
            # Not swallowed: what's known is unread, with its reason. A directive the record holds
            # for a kind no longer declared is a `ValueError`, named by its type.
            return Unread(_why(error))
        return found, Known(
            directives=directives, house_rule_kinds=HOUSE_RULE_KINDS, turned_off=turned_off
        )

    def limits(self, member: MemberName) -> tuple[Member, tuple[VersionLimit, ...]]:
        found, _, entries = self._onboarded(member)
        return found, limits_set(entries, found)

    def release_part(self, member: MemberName) -> tuple[Member, ReleasePart]:
        found, force, _ = self._in_force(member)
        part = force.onboarded.release_part(found)
        if isinstance(part, Deploys):
            part = replace(part, off=force.off, not_deployed_yet=self._not_deployed(member, force))
        return found, part

    def _not_deployed(self, member: MemberName, force: InForce) -> bool:
        """Whether nothing answered at the app's addresses when its onboarding was approved, and
        Release hasn't deployed it since."""
        at = force.onboarded.deploys
        if at is None or not force.not_deployed_yet:
            return False
        try:
            return not self._deployed(member, at.app)
        except Exception as error:
            # Not swallowed: raised as unread, by its type; its text can hold a row's.
            why = _why(error)
            raise MemberUnreadError(f"the member's works couldn't be read: {why}") from None

    def feature(self, member: MemberName, feature: ReadyFor) -> FeatureInForce:
        """Whether `feature` is on for the member, by the onboarding in force."""
        try:
            _, force, _ = self._in_force(member)
        except MemberUnreadError as error:
            # Not swallowed: couldn't check, with its reason.
            return FeatureInForce(FeatureIs.COULDNT_CHECK, str(error))
        return FeatureInForce(FeatureIs.OFF if feature in force.off else FeatureIs.ON)

    def make_part(self, member: MemberName) -> tuple[Member, MakePart]:
        found, onboarded, _ = self._onboarded(member)
        return found, onboarded.make_part(found)

    def databases(self, member: MemberName) -> tuple[Member, Databases]:
        found, force, _ = self._in_force(member)
        part = force.onboarded.databases_part(found)
        return found, replace(part, not_ready=force.databases_not_ready)

    def repository_of(self, member: MemberName) -> MemberRepository:
        _, onboarded, _ = self._onboarded(member)
        return MemberRepository(onboarded.github(), onboarded.resource)

    def npm_members(self) -> tuple[MemberName, ...]:
        return tuple(name for name, onboarded in self._listed() if onboarded.npm)

    def _listed(self) -> tuple[tuple[MemberName, Onboarded], ...]:
        """Each of the client's members, by name, with its onboarding in force. A member the record
        lists with no onboarding entry isn't one."""
        try:
            listed = self._listed_by.members(self._client.name)
        except Exception as error:
            # Not swallowed: raised as unread, by its type; its text can hold a row's.
            why = _why(error)
            raise MemberUnreadError(f"the client's members couldn't be listed: {why}") from None
        found = ((name, self._read(name)[0]) for name in listed)
        return tuple((name, force.onboarded) for name, force in found if force is not None)

    def _onboarded(self, member: MemberName) -> tuple[Member, Onboarded, Sequence[MemberEntry]]:
        found, force, entries = self._in_force(member)
        return found, force.onboarded, entries

    def _in_force(self, member: MemberName) -> tuple[Member, InForce, Sequence[MemberEntry]]:
        if member.client != self._client.name:
            raise MemberUnreadError("the member is another client's")
        force, entries = self._read(member)
        if force is None:
            raise MemberUnreadError("the member's record holds no onboarding entry")
        return Member(member.name, self._client), force, entries

    def _read(self, member: MemberName) -> tuple[InForce | None, Sequence[MemberEntry]]:
        """The member's onboarding in force, or None, and its entries."""
        try:
            entries = self._record.entries(member)
            return in_force(entries), entries
        except Exception as error:
            # Not swallowed: raised as unread, by its type; its text can hold a row's.
            why = _why(error)
            raise MemberUnreadError(f"the member's record couldn't be read: {why}") from None


def _why(error: Exception) -> str:
    return str(error) if type(error) is MemberUnreadError else type(error).__name__
