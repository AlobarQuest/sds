"""Rule 31 on the page: an answer covers a proposal version's stored content, so all of it is in
plain view, and never only in the technical detail that's closed at first."""

import json
import re

import pytest

from sds.change_manager.entry_text import TO_THE_CLIENT
from sds.change_manager.page_text import PART_LABELS
from sds.change_manager.reading import Version
from sds.change_manager.version_shown import ITEM_TEXT, version_shown
from sds.propose.proposal_version import encoding_of
from sds.record.samples import VERSION
from tests.change_manager.made_up_pages.test_every_page import PlainView

CONTENT = json.loads(VERSION.encoding())


def version(**changed):
    encoding = encoding_of(CONTENT | changed)
    return Version(work="a-work", number=1, encoding=encoding, may_answer=True, refusal=None)


def plain(voice=TO_THE_CLIENT, **changed):
    return PlainView(version_shown(version(**changed), voice)).text


def words_in(value):
    """Each text in a JSON value, at any depth, but the kinds of item, which have words."""
    if isinstance(value, str):
        return [] if value in ITEM_TEXT else [" ".join(value.split())]
    if isinstance(value, dict):
        value = list(value.values())
    return [each for item in value or [] for each in words_in(item)]


def test_rule_31_every_text_the_answer_covers_is_in_plain_view():
    changed = {
        "settings": [{"name": "PAGE_SIZE", "value": " a new\n  value "}],
        "dependency": {"name": "dep", "old": "1.0.0", "new": "1.1.0"},
        "advisory": {"ids": ["GHSA-1", "GHSA-2"], "vulnerable": "<1.1.0"},
    }
    text = plain(**changed)
    for each in words_in(CONTENT | changed):
        assert each in text


def test_rule_31_a_new_value_keeps_each_of_its_characters():
    value = " two\n  lines <b>"
    shown = version_shown(version(settings=[{"name": "A", "value": value}]), TO_THE_CLIENT)
    assert "<pre>\n two\n  lines &lt;b&gt;</pre>" in shown


def test_rule_31_a_new_value_thats_empty_is_said_in_words():
    assert "new value: an empty value" in plain(settings=[{"name": "A", "value": ""}])


@pytest.mark.parametrize("part", [part for part in PART_LABELS if part != "kind"])
@pytest.mark.parametrize("given", ["made-up", 7, ["made-up", {"a": 7}], {"b": ["made-up", 7]}])
def test_rule_31_a_part_in_a_shape_no_page_expects_is_still_in_plain_view(part, given):
    text = plain(**{part: given})
    for each in re.findall(r"made-up|7", json.dumps(given)):
        assert each in text
    assert not re.search(r'[{\[]"', text)
