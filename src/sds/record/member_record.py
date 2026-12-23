"""What the record gives for entries about a member. Intake's "something happened" door uses it, and
the readers of a member's parts list the client's members with `MemberList`."""

from collections.abc import Sequence
from typing import Protocol

from sds.record.member_entries import MemberEntry, MemberName


class MemberRecord(Protocol):
    def entries(self, member: MemberName) -> Sequence[MemberEntry]:
        """Every entry about the member, whole, in the order they were added. None: an empty one."""
        ...

    def add(self, entry: MemberEntry) -> None:
        """Add the entry, as one act. It's the one path that adds an entry about a member.

        A repeat adds nothing, and a conflicting entry raises: `member_entries.is_repeat` says
        which. No entry is ever changed or removed. A kind that `bodies.MEMBER_KINDS` doesn't list
        raises. After the repeat check, an onboarding's answer to any but the onboarding proposed
        last, and onboarding's entry or a correction before the client approved it, raise
        `RefusedOnboardingError`: `onboarding_approval.refusal_of_onboarding` says which.

        An entry that holds a secret's shape (`sds.checks.secret_shapes`) raises, without repeating
        it, and nothing is added. That's checked before whether it's a repeat, so a repeat of a
        stored entry that holds one raises too.
        """
        ...


class MemberList(Protocol):
    def members(self, client: str) -> tuple[MemberName, ...]:
        """Each of the client's members the record holds an entry about, once, by name. None: an
        empty one. It only reads."""
        ...
