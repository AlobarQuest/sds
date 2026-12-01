"""Rule 28 on the "add a request" path: it only adds. A correction is a new request."""

import ast
from pathlib import Path

from sds.intake import add_a_request as path
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import Refusal, Taken


def test_rule_28_a_request_sent_again_adds_nothing(work_record, checker, asked):
    request = asked()
    for _ in range(2):
        assert add_a_request(work_record, checker, request).taken is Taken.STORED
    assert len(work_record.entries(request.name)) == 1


def test_rule_28_a_different_text_under_a_stored_name_changes_nothing(work_record, checker, asked):
    first = asked()
    assert add_a_request(work_record, checker, first).taken is Taken.STORED
    kept = work_record.entries(first.name)
    answer = add_a_request(work_record, checker, asked(text="Remove the bookings page."))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.ANOTHER_REQUEST
    assert work_record.entries(first.name) == kept
    assert work_record.entries(first.name)[0].text == first.text


def test_rule_28_a_correction_is_a_new_request_and_the_first_stays(work_record, checker, asked):
    first = asked()
    correction = asked(name=f"{first.name}, corrected", text="Add the page for next month too.")
    for request in (first, correction):
        assert add_a_request(work_record, checker, request).taken is Taken.STORED
    assert [entry.text for entry in work_record.entries(first.name)] == [first.text]
    assert [entry.text for entry in work_record.entries(correction.name)] == [correction.text]


def test_rule_28_the_path_calls_nothing_on_the_record_but_add():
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
    assert called == {"add"}
