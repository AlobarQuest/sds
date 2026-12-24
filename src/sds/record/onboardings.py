"""The client's onboardings, as the instance's paths read and answer them (HQ decision D-174).

`Onboardings` is one client's member record, with the list of its members: the client's paths add
an onboarding's answer through the record's one path, and the reads give `shown`, or one member's
with `shown_for`. A member's
onboarding is the onboarding proposed last for it, with the client's answer to it, if any. Members
come in their names' order; a member with no onboarding proposed has none shown. A record that
can't be read raises, so the read gives couldn't check, never a shorter list. The read adds
nothing (rule 28).
"""

from collections.abc import Sequence
from dataclasses import dataclass

from sds.record.member_entries import MemberEntry, MemberName
from sds.record.member_record import MemberList, MemberRecord
from sds.record.onboarding_approval import answer_to, latest_proposed
from sds.record.onboarding_entries import OnboardingAnswered, OnboardingProposed


@dataclass(frozen=True, kw_only=True)
class ShownOnboarding:
    """The onboarding proposed last for a member, and the client's answer to it, or None."""

    proposed: OnboardingProposed
    answer: OnboardingAnswered | None


@dataclass(frozen=True)
class Onboardings:
    """`client` is the instance's client's name; `record` and `listed` are its member record."""

    client: str
    record: MemberRecord
    listed: MemberList

    def entries(self, member: str) -> Sequence[MemberEntry]:
        return self.record.entries(MemberName(client=self.client, name=member))

    def add(self, entry: MemberEntry) -> None:
        self.record.add(entry)

    def shown(self) -> tuple[ShownOnboarding, ...]:
        each = (self.shown_for(member.name) for member in self.listed.members(self.client))
        return tuple(shown for shown in each if shown is not None)

    def shown_for(self, member: str) -> ShownOnboarding | None:
        """The member's onboarding, read without another member's, or None with none proposed."""
        entries = self.entries(member)
        proposed = latest_proposed(entries)
        if proposed is None:
            return None
        return ShownOnboarding(proposed=proposed, answer=answer_to(entries, proposed))
