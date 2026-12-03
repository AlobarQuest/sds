"""Rule 28 at Intake's two doors: each only adds. A correction is a new entry."""

import ast
from dataclasses import replace
from pathlib import Path

from sds.intake import add_a_request as path
from sds.intake import something_happened as door
from sds.intake.add_a_request import add_a_request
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


def test_rule_28_a_request_sent_again_adds_nothing(portfolio, work_record, checker, asked):
    request = asked()
    for _ in range(2):
        assert add_a_request(work_record, checker, portfolio, request).taken is Taken.STORED
    assert len(work_record.entries(request.name)) == 1


def test_rule_28_a_different_text_under_a_stored_name_changes_nothing(
    portfolio, work_record, checker, asked
):
    first = asked()
    assert add_a_request(work_record, checker, portfolio, first).taken is Taken.STORED
    kept = work_record.entries(first.name)
    answer = add_a_request(work_record, checker, portfolio, asked(text="Remove the bookings page."))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.ANOTHER_REQUEST
    assert work_record.entries(first.name) == kept
    assert work_record.entries(first.name)[0].text == first.text


def test_rule_28_a_correction_is_a_new_request_and_the_first_stays(
    portfolio, work_record, checker, asked
):
    first = asked()
    correction = asked(name=f"{first.name}, corrected", text="Add the page for next month too.")
    for request in (first, correction):
        assert add_a_request(work_record, checker, portfolio, request).taken is Taken.STORED
    assert [entry.text for entry in work_record.entries(first.name)] == [first.text]
    assert [entry.text for entry in work_record.entries(correction.name)] == [correction.text]


def test_rule_28_the_path_only_reads_the_record_and_adds_to_it():
    """The record's contract has no way to change a row; the path uses no other way in either."""
    tree = ast.parse(Path(path.__file__).read_text())
    called = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "record"
    }
    assert called == {"entries", "add"}
