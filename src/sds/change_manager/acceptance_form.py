"""The acceptance form's body, read and checked with no form parser (rule 30; D-132).

The form's type and its cap are the answer form's: the acceptance route checks the type and reads
the body under the cap with `answer_form.is_a_form` and `body_under_the_cap`, the one home of each,
before it's given here. The body must parse strictly: each of `FIELDS` at most once and no other,
the acceptance present and one of `Acceptance`'s. Percent escapes are undone as strict UTF-8. A
blank reason is none, since a browser sends the reason's box empty when the person writes nothing;
a reason with accept isn't an acceptance form, since the instance would refuse it.
"""

from dataclasses import dataclass, field
from typing import Final
from urllib.parse import parse_qsl

from sds.change_manager.caller import Acceptance

ACCEPTANCE: Final = "acceptance"
REASON: Final = "reason"
FIELDS: Final = frozenset({ACCEPTANCE, REASON})


@dataclass(frozen=True)
class PostedAcceptance:
    """The acceptance the form gives, and the reason or none."""

    acceptance: Acceptance
    reason: str | None = field(repr=False)


def posted_acceptance(body: bytes) -> PostedAcceptance | None:
    """The acceptance the body gives, or None for one that isn't an acceptance form."""
    try:
        pairs = parse_qsl(
            body.decode("utf-8"),
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=len(FIELDS),
        )
    except ValueError:
        # Not swallowed: a body that isn't UTF-8, or doesn't parse, isn't an acceptance form.
        return None
    names = [name for name, _value in pairs]
    if len(set(names)) != len(names) or not set(names) <= FIELDS:
        return None
    given = dict(pairs)
    if given.get(ACCEPTANCE) not in {one.value for one in Acceptance}:
        return None
    acceptance = Acceptance(given[ACCEPTANCE])
    reason = given.get(REASON, "")
    if not reason.strip():
        return PostedAcceptance(acceptance, None)
    if acceptance is Acceptance.ACCEPT:
        return None
    return PostedAcceptance(acceptance, reason)
