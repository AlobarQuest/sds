"""Rule 28: each change to a member's directives, version limits, and house rules is an entry of
its own. The same one sent again adds nothing, and no earlier entry is changed or removed."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.members_and_directives.kinds_of_change import WITHIN_ITS_MAJOR_VERSION
from sds.orchestrator.entries import ConflictError
from sds.record.member_parts import DirectiveSet
from sds.record.samples import CLIENT, NOON
from tests.members_and_directives.changes_in_force.conftest import (
    THE_NAME,
    directive,
    limit,
    switch,
)


def test_rule_28_every_change_is_kept_and_the_same_one_sent_again_adds_nothing(record):
    before = record.entries(THE_NAME)
    changes = (
        DirectiveSet(member=THE_NAME, kind=WITHIN_ITS_MAJOR_VERSION.name, by=CLIENT, at=NOON),
        directive(2, on=False),
        directive(3, on=True),
        limit(1, "2.0.0"),
        limit(2, None),
        limit(3, "2.0.0"),
        switch(4, 1, on=False),
        switch(5, 1, on=False),
        switch(4, 2, on=True),
    )
    for change in changes:
        record.add(change)
        record.add(replace(change, at=change.at + timedelta(hours=1)))
    for change in changes:
        record.add(change)

    assert record.entries(THE_NAME) == (*before, *changes)


def test_rule_28_another_change_with_a_taken_number_is_refused(record):
    record.add(directive(1, on=True))
    kept = record.entries(THE_NAME)

    with pytest.raises(ConflictError):
        record.add(directive(1, on=False))

    assert record.entries(THE_NAME) == kept
