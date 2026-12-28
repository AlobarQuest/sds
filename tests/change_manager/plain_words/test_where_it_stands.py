"""Where a work stands is said in sentences, and what the read couldn't check or say never reads as
finished."""

from typing import Any

import pytest

from sds.change_manager import page_text as text
from sds.change_manager.entry_text import STAGE_TEXT, UNKNOWN_STAGE
from sds.change_manager.pages import place_shown
from sds.change_manager.reading import Place
from tests.change_manager.made_up_pages.test_every_page import PlainView
from tests.change_manager.test_reading import PLACE

ENDINGS = {
    text.IS_STOPPED,
    text.IS_CANCELLED,
    text.IS_CLOSED,
    text.IS_FINISHED,
    text.ISNT_FINISHED,
    text.MAY_HAVE_STEPS_LEFT,
}


def place(**changed):
    given: dict[str, Any] = PLACE | {"setting_changed_but_not_deployed": (), "may_do": ()} | changed
    return Place(**given)


@pytest.mark.parametrize(
    ("changed", "said"),
    [
        ({}, {text.ISNT_FINISHED}),
        ({"finished": True}, {text.IS_FINISHED}),
        ({"stopped": True}, {text.IS_STOPPED}),
        ({"finished": True, "stopped": True}, {text.IS_STOPPED}),
        ({"cancelled": True}, {text.IS_CANCELLED, text.MAY_HAVE_STEPS_LEFT}),
        ({"closed": True, "finished": True}, {text.IS_CLOSED, text.IS_FINISHED}),
        (
            {"cancelled": True, "closed": True, "stopped": True},
            {text.IS_CANCELLED, text.IS_CLOSED, text.IS_STOPPED, text.MAY_HAVE_STEPS_LEFT},
        ),
    ],
    ids=lambda given: ", ".join(sorted(given)) if type(given) is dict else "",
)
def test_each_status_is_a_sentence(changed, said):
    shown = PlainView(place_shown(place(**changed))).text
    assert {each for each in ENDINGS if each in shown} == said


def test_the_stage_and_the_round_are_in_words():
    shown = PlainView(place_shown(place(stage="Verify", round=2))).text
    assert f"{text.STANDS_AT} {STAGE_TEXT['Verify']}." in shown
    assert f"{text.ROUND} 2." in shown


def line(stage, outcome):
    return {"kind": "StageLine", "stage": stage, "body": {"outcome": outcome}}


UNCHANGED = [line("Make", "nothing was needed"), line("Release", "nothing was needed")]


@pytest.mark.parametrize(
    ("entries", "said"),
    [
        ([], text.ENDED),
        ([line("Make", "done"), line("Release", "done")], text.ENDED),
        (UNCHANGED, text.ENDED_UNCHANGED),
        # A round that made something, and no line at all from a stage, aren't nothing changed.
        ([line("Make", "done"), *UNCHANGED], text.ENDED),
        (UNCHANGED[:1], text.ENDED),
        ([*UNCHANGED, {"kind": "NotAccepted"}], text.ENDED_NOT_ACCEPTED),
    ],
)
def test_ended_work_says_how_it_ended_and_never_what_a_stage_would_do(entries, said):
    shown = PlainView(place_shown(place(finished=True), entries)).text
    assert said in shown
    assert not [each for each in STAGE_TEXT.values() if each in shown]


def test_work_that_hasnt_ended_isnt_said_to_have_ended():
    shown = place_shown(place(), UNCHANGED)
    assert text.ENDED_UNCHANGED not in shown and text.ENDED not in shown


def test_a_stage_with_no_words_is_named_only_in_the_technical_detail():
    shown = place_shown(place(stage="Made up"))
    assert UNKNOWN_STAGE in shown and "Made up" in shown
    assert "Made up" not in PlainView(shown).text


def test_the_commit_the_app_runs_is_in_the_technical_detail():
    shown = place_shown(place(runs_while_the_branch_catches_up="1" * 40))
    assert "1" * 40 in shown
    assert "1" * 40 not in PlainView(shown).text
