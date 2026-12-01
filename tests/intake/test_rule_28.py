"""Rule 28 at the "something happened" door: it only adds. A correction is a new entry."""

import ast
from dataclasses import replace
from pathlib import Path

from sds.intake import something_happened as door
from sds.intake.answers import Refusal, Taken
from sds.intake.something_happened import something_happened
from sds.record.samples import WARDEN


def test_rule_28_a_different_fact_under_a_stored_name_changes_nothing(
    in_memory, portfolio, reported
):
    first = reported()
    assert something_happened(in_memory, portfolio, first).taken is Taken.STORED
    kept = in_memory.entries(first.member)
    for changed in (
        reported(happened="a backup failed"),
        reported(by=WARDEN),
    ):
        answer = something_happened(in_memory, portfolio, changed)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.A_CONFLICT
        assert in_memory.entries(first.member) == kept


def test_rule_28_a_correction_is_a_new_entry_and_the_first_stays(in_memory, portfolio, reported):
    first = reported()
    correction = reported(fact="backup 2026-01-01, corrected", happened="the backup failed")
    for fact in (first, correction):
        assert something_happened(in_memory, portfolio, fact).taken is Taken.STORED
    entries = in_memory.entries(first.member)
    assert [(entry.fact, entry.happened) for entry in entries] == [
        (first.fact, first.happened),
        (correction.fact, correction.happened),
    ]


def test_rule_28_every_refusal_leaves_the_record_as_it_was(in_memory, portfolio, reported):
    assert something_happened(in_memory, portfolio, reported()).taken is Taken.STORED
    kept = in_memory.entries(reported().member)
    for refused in (
        reported(fact=" "),
        reported(happened="a backup failed"),
        reported(member=replace(reported().member, name="member-3")),
        reported(fact="backup\x00"),
    ):
        assert something_happened(in_memory, portfolio, refused).taken is Taken.REFUSED
        assert in_memory.entries(reported().member) == kept


def test_rule_28_the_door_calls_nothing_on_the_record_but_add():
    """The record's contract has no way to change a row; the door uses no other way in either."""
    tree = ast.parse(Path(door.__file__).read_text())
    called = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "record"
    }
    assert called == {"add"}
