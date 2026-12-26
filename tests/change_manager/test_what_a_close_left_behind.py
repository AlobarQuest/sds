"""The sentences for what a close left behind, by what the instance's reply says: couldn't check
never reads as nothing to say, whatever the other answer is, and a setting's name is escaped."""

import html

import pytest

from sds.change_manager import page_text
from sds.change_manager.pages import place_shown
from sds.instance.web import wire
from tests.change_manager.test_reading import PLACE
from tests.change_manager.test_rule_30 import changed, read_with

MERGE = {
    True: [page_text.MERGED_NOT_LIVE],
    None: [page_text.MERGE_COULDNT_CHECK],
    False: [],
}
SETTINGS = {
    ("PAGE_SIZE", "THEME"): [f"{page_text.SETTINGS_NOT_DEPLOYED} PAGE_SIZE, THEME."],
    None: [page_text.SETTINGS_COULDNT_CHECK],
    (): [],
}


@pytest.fixture
def shown(caller, instance, token, work_body):
    """What the page shows of a place whose two answers are the ones given."""

    def show(merged, settings):
        place = PLACE | {
            wire.MERGED_BUT_NOT_DEPLOYED: merged,
            wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: None if settings is None else list(settings),
        }
        body = changed(work_body, wire.WORK, wire.PLACE, to=place)
        return place_shown(read_with(caller, instance, token, body).given.place)

    return show


@pytest.mark.parametrize("merged", MERGE)
@pytest.mark.parametrize("settings", SETTINGS)
def test_each_answer_has_its_own_sentence_and_nothing_to_say_has_none(shown, merged, settings):
    said = "".join(f"<p>{html.escape(each)}</p>" for each in MERGE[merged] + SETTINGS[settings])
    assert shown(merged, settings).startswith(f"{said}<p>{page_text.STANDS_AT}")


def test_a_settings_name_is_escaped(shown):
    page = shown(False, ("<b>made up</b>",))
    assert "<b>made up</b>" not in page
    assert "&lt;b&gt;made up&lt;/b&gt;" in page
