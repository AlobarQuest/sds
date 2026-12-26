"""Rule 31: an approval is tied to the fingerprint of the exact thing approved. A takeover is part
of what the client approves, so the fingerprint covers all of it; and nothing is recorded as
onboarded for one before the client approves it."""

import copy
from dataclasses import replace

import pytest

from sds.members_and_directives.onboarding_proposal import fingerprint_of_content
from sds.record.errors import RefusedOnboardingError
from sds.record.last_release import MEMBER
from sds.record.onboarding_approval import asked_before
from sds.record.onboarding_in_force import correction_in_force, in_force
from sds.record.samples import (
    NOON,
    WARDEN,
    onboarded,
    onboarding_approved,
    onboarding_correction,
)
from tests.record.conftest import InMemoryMemberRecord
from tests.record.onboarding.take_over.conftest import UNCHECKED, WHOLE, approval, proposed_of

ENTRY = replace(onboarded(MEMBER), databases=("database-resource-1",))

PROPOSED_NAME = "5e11078f5cda5d04869ff761ed0685bfaa41d67ed96a0ff79749ea6ceaf2c05b"
CORRECTION_NAME = "3621fd3c5f1d8fb29159d4b6f927b4b6c675826aba63ccbe9819fb378e0dc9f8"


def places(value, at=()):
    """The place of each value and each list in `value`, at any depth."""
    if isinstance(value, dict):
        for key, held in value.items():
            yield from places(held, (*at, key))
        return
    yield at
    if isinstance(value, list):
        for number, held in enumerate(value):
            yield from places(held, (*at, number))


def changed(body, at):
    """`body` with the value at `at` in its takeover changed, or a list there one longer."""
    body = copy.deepcopy(body)
    held = body["take_over"]
    for part in at[:-1]:
        held = held[part]
    was = held[at[-1]]
    if isinstance(was, list):
        was.append(copy.deepcopy(was[0]) if was else "x")
    else:
        held[at[-1]] = f"{was}x"
    return body


@pytest.mark.parametrize(
    ("body", "at"),
    [
        (body, at)
        for body in (WHOLE, UNCHECKED)
        for at in places(body["take_over"])
        # An empty list of objects takes no made-up item; the whole body's has one.
        if at != ("other_database_hosts",) or body is WHOLE
    ],
    ids=str,
)
def test_rule_31_a_change_to_any_value_of_a_takeover_is_another_fingerprint(body, at):
    assert fingerprint_of_content(changed(body, at)) != fingerprint_of_content(body)


def test_rule_31_a_part_that_couldnt_be_checked_isnt_the_same_as_one_that_was(body):
    body["take_over"]["domains"] = {"couldnt_check": "the hosting answered 502"}
    assert fingerprint_of_content(body) != fingerprint_of_content(WHOLE)


def test_rule_31_a_proposal_with_no_takeover_keeps_the_fingerprint_it_had():
    """Each is pinned, as the code before the part gave it."""
    without = {part: held for part, held in WHOLE.items() if part != "take_over"}
    assert fingerprint_of_content(without) != fingerprint_of_content(WHOLE)
    assert onboarding_approved(MEMBER)[0].name == PROPOSED_NAME
    assert onboarding_correction(MEMBER).name == CORRECTION_NAME


def test_rule_31_a_takeover_is_recorded_as_onboarded_only_once_the_client_approved_it():
    record = InMemoryMemberRecord()
    proposed = proposed_of(WHOLE)
    record.add(proposed)
    assert proposed.footprint() == ENTRY.footprint()
    with pytest.raises(RefusedOnboardingError):
        record.add(ENTRY)
    record.add(approval(proposed))
    with pytest.raises(RefusedOnboardingError):
        record.add(replace(ENTRY, databases=()))
    record.add(ENTRY)
    force = in_force(record.entries(MEMBER))
    assert force is not None and force.proposed == proposed


def test_rule_31_a_takeover_corrects_an_onboarding_only_once_the_client_approved_it():
    record = InMemoryMemberRecord()
    proposed = proposed_of(WHOLE)
    for entry in (*onboarding_approved(MEMBER), onboarded(MEMBER), proposed):
        record.add(entry)
    correction = correction_in_force(proposed, WARDEN, NOON)
    with pytest.raises(RefusedOnboardingError):
        record.add(correction)
    record.add(approval(proposed))
    record.add(correction)
    force = in_force(record.entries(MEMBER))
    assert force is not None and force.proposed == proposed


def test_rule_31_a_takeover_never_asks_what_an_onboarding_without_one_asked():
    takes = proposed_of(WHOLE)
    without = replace(takes, take_over=None)
    assert asked_before([takes], without) is None
    assert asked_before([without], takes) is None
    assert asked_before([takes], takes) == takes
