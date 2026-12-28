"""How a value is shown: in plain view in words, with nothing left out, and in the technical detail
exactly as it's held. Both are escaped."""

import pytest

from sds.change_manager.shown import exact_columns, exactly, in_words, listed, technical_detail


@pytest.mark.parametrize(
    ("value", "said"),
    [
        ("a <b> & 'c'", "a &lt;b&gt; &amp; &#x27;c&#x27;"),
        ("\ud800", "?"),
        (True, "Yes"),
        (False, "No"),
        (None, "None"),
        ([], "None"),
        ({}, "None"),
        (0, "0"),
        (["a", 2], "a, 2"),
        ({"made_up": ["<x>", True], "b": {"c": None}}, "made up: &lt;x&gt;, Yes; b: c: None"),
    ],
)
def test_any_value_is_in_words_and_escaped(value, said):
    assert in_words(value) == said


def test_the_technical_detail_is_closed_at_first_and_holds_the_value_as_it_is():
    shown = technical_detail(exact_columns({"<name>": {"done": True}, "text": "<b>"}))
    assert shown.startswith("<details><summary>")
    assert "&quot;done&quot;: true" in shown
    assert "&lt;name&gt;" in shown and "&lt;b&gt;" in shown and "<b>" not in shown


def test_text_is_exact_without_quotes_and_a_list_of_none_says_so():
    assert exactly("as it is") == "as it is"
    assert listed([]) == "None"
