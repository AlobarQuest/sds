"""Every word here is made up, so that this file holds no listed word."""

import pytest

from sds.checks.word_list import Word
from sds.checks.word_matches import find_words

PLAIN = Word("flim", "", "flam")
Y_WORD = Word("grobby", "", "grob")
CH_WORD = Word("zatch", "", "zed")
NARROW = Word("snark", "a boojum", "quark")
PHRASE = Word("blue teapot", "", "kettle")
ARTICLE = Word("binding a gizmo", "", "gluing")
HYPHEN = Word("semi-flim", "", "flam")
WORDS = (PLAIN, Y_WORD, CH_WORD, NARROW, PHRASE, ARTICLE, HYPHEN)


def found(text):
    return [(match.word.word, text[match.start : match.end]) for match in find_words(text, WORDS)]


@pytest.mark.parametrize(
    "text",
    [
        "flim",
        "FLIM",
        "FlIm",
        "flims",
        "FLIMS",
        "FLIMs",
        "flim's",
        "a_flim_b",
        "_flim",
        "flim2",
        "flimCount",
        "flimsCount",
        "myFlim",
        "myFLIMCount",
        "HTTPFlim",
        "myFLIMsHeld",
        "café_flim",
        '"flim"',
        "(flim)",
        "pre-flim",
        "%20flim",
        "\\nflim",
        "\\tflims",
        "\\x1bflim",
        "\\u00e9flim",
        "\\bflim\\b",
    ],
)
def test_a_word_is_found(text):
    assert [word for word, _ in found(text)] == ["flim"]


@pytest.mark.parametrize("text", ["", "reflim", "flimsy", "flimed", "Reflim", "skimflims", "fli m"])
def test_another_word_is_not_found(text):
    assert found(text) == []


@pytest.mark.parametrize("text", ["grobby", "grobbies", "GROBBIES"])
def test_a_plural_in_ies(text):
    assert [word for word, _ in found(text)] == ["grobby"]


@pytest.mark.parametrize("text", ["zatch", "zatches"])
def test_a_plural_in_es(text):
    assert [word for word, _ in found(text)] == ["zatch"]


def test_a_word_listed_in_one_sense_is_found_in_every_sense():
    assert found("the snarks") == [("snark", "snarks")]


@pytest.mark.parametrize(
    "text",
    [
        "blue teapot",
        "blue teapots",
        "blue_teapot",
        "BLUE_TEAPOT",
        "BlueTeapot",
        "blueTeapots",
        "blueteapot",
        "BLUETEAPOTS",
        "myBlueteapot",
        "blue-teapot",
        "blue **teapot**",
        "# a blue\n# teapot",
        'f("blue "\n  "teapot")',
        "blue the teapot",
        "blue.teapot",
        "blue/teapot",
        "blue\\nteapot",
        "blue\r\n    teapot",
    ],
)
def test_a_phrase_is_found(text):
    assert [word for word, _ in found(text)] == ["blue teapot"]


@pytest.mark.parametrize(
    "text",
    [
        "blue",
        "teapot",
        "blue big teapot",
        "teapot blue",
        "bluer teapot",
        "blue. Teapot",
        "blue, teapot",
        "blue; teapot",
        "blue(teapot)",
        "blue 5 teapot",
        "blue\n\nteapot",
    ],
)
def test_part_of_a_phrase_is_not_found(text):
    assert found(text) == []


@pytest.mark.parametrize(
    "text", ["binding a gizmo", "binding the gizmos", "binding gizmos", "binding_gizmo"]
)
def test_an_article_in_a_phrase_can_differ(text):
    assert [word for word, _ in found(text)] == ["binding a gizmo"]


@pytest.mark.parametrize("text", ["semi-flim", "semi flims", "semiFlim"])
def test_the_longest_is_the_one_named(text):
    assert found(text) == [("semi-flim", text)]


def test_each_one_is_found_in_the_texts_order():
    assert found("zatch, flim, and flims") == [
        ("zatch", "zatch"),
        ("flim", "flim"),
        ("flim", "flims"),
    ]
