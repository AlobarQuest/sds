"""Rule 31, the "add an answer" path's part: an approval is tied to the proven identity of whoever
gave it and to the fingerprint of the exact proposal version approved, and it's recorded as a
person's."""

import pytest

from sds.identity_and_secrets.values import fingerprint_of
from sds.intake.answers import STORED, Refusal
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import Answer, Answered, Proposed
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION, VERSION_2
from tests.decide.conftest import WHO_ANSWERED


@pytest.mark.parametrize("said", Answer)
def test_rule_31_the_entry_names_the_person_and_the_versions_fingerprint(
    at_decide, answer, arrival, said
):
    assert answer(arrival(answer=said)) == STORED
    [entry] = at_decide.of(Answered)
    [stored] = at_decide.of(Proposed)
    assert entry.by == WHO_ANSWERED
    assert entry.by.kind is ActorKind.PERSON_AT_THE_CLIENT
    assert entry.fingerprint == fingerprint(stored.version) == fingerprint(VERSION)


def test_rule_31_a_fingerprint_that_doesnt_match_is_refused(at_decide, answer, arrival):
    found = answer(arrival(fingerprint=fingerprint_of(VERSION.encoding() + " ")))
    assert found.refusal is Refusal.NOT_THE_VERSION
    assert at_decide.of(Answered) == []


def test_rule_31_a_fingerprint_of_another_version_is_refused(at_decide, answer, arrival):
    """The fingerprint of version 2's content, sent with version 1's number."""
    found = answer(arrival(fingerprint=fingerprint(VERSION_2)))
    assert found.refusal is Refusal.NOT_THE_VERSION
    assert at_decide.of(Answered) == []


def test_rule_31_the_fingerprint_is_computed_from_the_stored_version(at_decide, answer):
    """The stored version is read back from the record, and its fingerprint computed from it."""
    answer()
    [entry] = at_decide.of(Answered)
    [stored] = at_decide.of(Proposed)
    assert entry.fingerprint == fingerprint_of(stored.version.encoding())
