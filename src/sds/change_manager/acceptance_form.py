"""The acceptance form's body, read and checked with no form parser (rule 30; D-132).

The form's type and its cap are the answer form's: the acceptance route checks the type and reads
the body under the cap with `answer_form.is_a_form` and `body_under_the_cap`, the one home of each,
before it's given here. The body is read by `answer_form.fields_of`, the forms' one strict reader,
with `FIELDS`; the acceptance must be present and one of `Acceptance`'s. The reason box's name is
`answer_form.REASON`, the same on both forms. A blank reason is none, since a browser sends the
reason's box empty when the person writes nothing; a reason with accept isn't an acceptance form,
since the instance would refuse it.
"""

from dataclasses import dataclass, field
from typing import Final

from sds.change_manager.answer_form import REASON, fields_of
from sds.change_manager.caller import Acceptance

ACCEPTANCE: Final = "acceptance"
FIELDS: Final = frozenset({ACCEPTANCE, REASON})


@dataclass(frozen=True)
class PostedAcceptance:
    """The acceptance the form gives, and the reason or none."""

    acceptance: Acceptance
    reason: str | None = field(repr=False)


def posted_acceptance(body: bytes) -> PostedAcceptance | None:
    """The acceptance the body gives, or None for one that isn't an acceptance form."""
    given = fields_of(body, FIELDS)
    if given is None:
        return None
    if given.get(ACCEPTANCE) not in {one.value for one in Acceptance}:
        return None
    acceptance = Acceptance(given[ACCEPTANCE])
    reason = given.get(REASON, "")
    if not reason.strip():
        return PostedAcceptance(acceptance, None)
    if acceptance is Acceptance.ACCEPT:
        return None
    return PostedAcceptance(acceptance, reason)
