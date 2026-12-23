"""Rule 28: SDS only ever adds to the record, and a correction is a new entry. Onboarding run again
for a member that's onboarded keeps every entry there as it was, and adds its own after them."""

from sds.members_and_directives.onboard import Step
from tests.members_and_directives.onboarding.conftest import (
    MEMBER,
    WITH_ANOTHER_DATABASE,
    answer,
)


def test_rule_28_a_correction_adds_entries_and_changes_none(run, onboarded, record):
    before = record.entries(MEMBER)
    run(WITH_ANOTHER_DATABASE)
    answer(record)
    assert run(WITH_ANOTHER_DATABASE).step is Step.ONBOARDED
    after = record.entries(MEMBER)
    assert after[: len(before)] == before
    assert len(after) == len(before) + 3
