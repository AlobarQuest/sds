"""One numbered change to a member's record, for each path that adds one: the client's change to a
directive or a version limit (`sds.instance.web.part_change`), and the Warden's switch of a house
rule (`sds.instance.web.house_rule_switch`). Rules 11, 21, 28, and 30.

The page sends how many changes it showed that the change's subject had had, and the path numbers
the change one more than that. The member must be one of the client's onboarded ones. What the
record holds then says what becomes of the change:

- The subject has had as many changes as the page showed: the change is added, as one entry naming
  the person the token checker named (rule 11), unless its path refuses it for where the subject
  stands. When another change is added between the read and the add, the two have one number, so the
  record refuses the second, and so does this.
- It has had exactly one more, and that one is this very change by the same person: it's the same
  change sent again, so it's stored, and nothing is added (rule 21).
- Anything else: the page is out of date, and the change is refused.

A refused change records nothing, and neither does one that couldn't check before the add. No
answer repeats what arrived (rule 23).
"""

from collections.abc import Callable, Sequence

from sds.instance.web.wire import MOST_CHANGES
from sds.intake.answers import STORED, IntakeAnswer, Refusal, couldnt_check, refused
from sds.intake.keeping import MEMBER_KEYS, refusal_of, refusal_of_adding
from sds.record.changes_in_force import Standing
from sds.record.member_entries import MemberEntry
from sds.record.member_parts import Change
from sds.record.onboarding_in_force import in_force
from sds.record.onboardings import Onboardings


def is_a_count(changes: object) -> bool:
    """Whether it can be how many changes a page showed."""
    return type(changes) is int and 0 <= changes < MOST_CHANGES


def add_a_change[E: MemberEntry](
    onboardings: Onboardings,
    change: Change,
    standing_in: Callable[[Sequence[MemberEntry]], Standing[E] | None],
    refusal_where: Callable[[Standing[E] | None], Refusal | None],
) -> IntakeAnswer:
    """Stored, refused with its refusal by name, or couldn't check with a reason. `standing_in`
    gives where the change's subject stands in the member's entries, or None for one never changed,
    and `refusal_where` why the path refuses the next change there, or None."""
    refusal = refusal_of(change, MEMBER_KEYS)
    if refusal is not None:
        return refusal
    try:
        entries = onboardings.entries(change.member.name)
        onboarded = in_force(entries) is not None
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text, which
        # can repeat the member's name or a row.
        return couldnt_check(f"the member's record couldn't be read: {type(error).__name__}")
    if not onboarded:
        return refused(Refusal.NOT_A_MEMBER)
    standing = standing_in(entries)
    had = 0 if standing is None else standing.changes
    if standing is not None and had == change.number and standing.newest == change:
        return STORED
    if had != change.number - 1:
        return refused(Refusal.CHANGED_SINCE)
    why = refusal_where(standing)
    if why is not None:
        return refused(why)
    try:
        onboardings.add(change)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds. A
        # conflict is another change that has this one's number, so it was added first.
        return refusal_of_adding(error, Refusal.CHANGED_SINCE)
    return STORED
