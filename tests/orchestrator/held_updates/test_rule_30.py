"""Rule 30, and rule 23: a dependency's name and versions came from outside SDS, so no error the
read raises repeats them. It names the work and the round."""

import pytest

from sds.orchestrator.held_updates import HoldUnreadError, held_updates_of
from tests.orchestrator.held_updates.conftest import (
    ANOTHER_DEPENDENCY,
    DEPENDENCY,
    a_work,
    held,
    held_update_work,
    proposed,
)

VALUES = (
    DEPENDENCY.name,
    DEPENDENCY.old,
    DEPENDENCY.new,
    ANOTHER_DEPENDENCY.name,
    ANOTHER_DEPENDENCY.old,
    ANOTHER_DEPENDENCY.new,
)


def test_rule_30_two_updates_raise_with_no_dependencys_values():
    work = a_work()
    entries = (*held_update_work(work), proposed(work, 2, ANOTHER_DEPENDENCY))
    with pytest.raises(HoldUnreadError) as raised:
        held_updates_of(work, entries)
    said = str(raised.value)
    assert not [value for value in VALUES if value in said]
    assert work in said
    assert (raised.value.work, raised.value.round) == (work, 1)


def test_rule_30_held_work_with_no_member_raises_with_no_dependencys_values():
    work = a_work()
    entries = (proposed(work), held(work))
    with pytest.raises(HoldUnreadError) as raised:
        held_updates_of(work, entries)
    said = str(raised.value)
    assert not [value for value in VALUES if value in said]
    assert work in said
