"""Change Manager's page says which version the app runs while its default branch doesn't hold a
rollback yet, and nothing of it otherwise. Its reader takes the commit as text or null, and a place
whose value is of any other type, or that doesn't hold it, couldn't check (rule 30)."""

import html

import pytest

from sds.change_manager import page_text
from sds.change_manager.pages import place_shown
from sds.instance.web import wire
from tests.change_manager.test_reading import PLACE
from tests.change_manager.test_rule_30 import changed, couldnt, read_with

COMMIT = "1" * 40


def read_with_place(caller, instance, token, work_body, place):
    return read_with(caller, instance, token, changed(work_body, wire.WORK, wire.PLACE, to=place))


@pytest.fixture
def shown(caller, instance, token, work_body):
    """What the page shows for a place whose rollback's commit is the one given."""

    def show(said):
        place = PLACE | {wire.RUNS_WHILE_THE_BRANCH_CATCHES_UP: said}
        work = read_with_place(caller, instance, token, work_body, place).given
        return place_shown(work.place)

    return show


def test_the_page_says_which_version_runs_while_the_branch_catches_up(shown):
    page = shown(COMMIT)
    assert page_text.ROLLED_BACK_TO in page
    assert COMMIT in page
    assert html.escape(page_text.BRANCH_CATCHES_UP) in page


def test_the_page_says_nothing_of_a_rollback_otherwise(shown):
    page = shown(None)
    assert page_text.ROLLED_BACK_TO not in page
    assert html.escape(page_text.BRANCH_CATCHES_UP) not in page


def test_the_commit_is_escaped(shown):
    page = shown("<b>made up</b>")
    assert "<b>made up</b>" not in page
    assert "&lt;b&gt;made up&lt;/b&gt;" in page


@pytest.mark.parametrize("said", [True, 0, [], {}])
def test_any_other_type_couldnt_check(caller, instance, token, work_body, said):
    place = PLACE | {wire.RUNS_WHILE_THE_BRANCH_CATCHES_UP: said}
    assert couldnt(read_with_place(caller, instance, token, work_body, place))


def test_a_place_without_it_couldnt_check(caller, instance, token, work_body):
    key = wire.RUNS_WHILE_THE_BRANCH_CATCHES_UP
    place = {name: value for name, value in PLACE.items() if name != key}
    assert couldnt(read_with_place(caller, instance, token, work_body, place))
