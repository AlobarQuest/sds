"""Rule 30 at Propose: a proposal version's content is checked when it's made.

It will come from a model, so every bad part is refused by its name, and no refusal repeats the text
it refused. Each bad value here holds `WORDS`, which is looked for in the refusal.
"""

from dataclasses import replace

import pytest

from sds.propose.dependency import Dependency
from sds.propose.proposal_version import CONTENT_BYTES, ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch

WORDS = "words-of-a-refused-part"


def _version(**changed):
    parts = {
        "restatement": "Add a page that lists the open invoices.",
        "what_would_change": "A new page, and a link to it from the menu.",
        "may_touch": WhatItMayTouch(((ItemKind.FILE_PATH, "app/pages/invoices.py"),)),
        "client": "client-1",
        "member": "member-1",
        "what_the_client_sees": "An invoices page.",
        "breaks_asked_for": (),
        "follow_ups": (),
    }
    return ProposalVersion(**(parts | changed))


TEXTS = ("restatement", "what_would_change", "client", "what_the_client_sees")
LISTS = ("breaks_asked_for", "follow_ups")
NOT_TEXT = (None, 7, b"words-of-a-refused-part", ["words-of-a-refused-part"])
BLANK = ("", "  ", "\t\n")
# Half of a pair isn't UTF-8, the encoding the fingerprint states.
NOT_UTF_8 = f"{WORDS} \ud800"


def _refusal(make, *args, **kwargs):
    __tracebackhide__ = True
    with pytest.raises(ValueError) as refused:
        make(*args, **kwargs)
    message = str(refused.value)
    assert WORDS not in message, "the refusal repeats what it refused"
    assert refused.value.__cause__ is None
    assert refused.value.__suppress_context__ or refused.value.__context__ is None
    return message


@pytest.mark.parametrize("part", TEXTS)
@pytest.mark.parametrize("value", (*NOT_TEXT, *BLANK, NOT_UTF_8))
def test_rule_30_a_bad_text_part_is_refused_by_its_name(part, value):
    refused = _refusal(_version, **{part: value})
    assert part.replace("_", " ") in refused


@pytest.mark.parametrize("part", ("kind", "member"))
@pytest.mark.parametrize("value", (*(v for v in NOT_TEXT if v is not None), *BLANK, NOT_UTF_8))
def test_rule_30_a_kind_or_member_that_isnt_text_or_none_is_refused_by_its_name(part, value):
    assert part in _refusal(_version, **{part: value})


@pytest.mark.parametrize("part", LISTS)
@pytest.mark.parametrize(
    "value",
    [
        [WORDS],
        WORDS,
        None,
        *((value,) for value in (*NOT_TEXT, *BLANK, NOT_UTF_8)),
        ("fine", WORDS.encode()),
        (WORDS, WORDS),
    ],
)
def test_rule_30_a_bad_list_part_is_refused_by_its_name(part, value):
    refused = _refusal(_version, **{part: value})
    assert part.replace("_", " ") in refused


@pytest.mark.parametrize("value", [None, WORDS, ((ItemKind.SETTING, WORDS),)])
def test_rule_30_what_it_may_touch_that_isnt_its_list_is_refused_by_its_name(value):
    assert "what it may touch" in _refusal(_version, may_touch=value)


BAD_LISTS = {
    "an empty list": (),
    "a list that isn't a tuple": [(ItemKind.SETTING, WORDS)],
    "an entry that isn't a pair": ((ItemKind.SETTING, WORDS, WORDS),),
    "an entry that isn't a tuple": ([ItemKind.SETTING, WORDS],),
    "a kind that isn't declared": (("setting", WORDS),),
    "a kind given as its value": ((ItemKind.SETTING.value, WORDS),),
    "an item that isn't text": ((ItemKind.DATABASE, WORDS.encode()),),
    "a blank item": ((ItemKind.DATABASE, "  "),),
    "an item that isn't UTF-8": ((ItemKind.DATABASE, NOT_UTF_8),),
    "a duplicate": ((ItemKind.SETTING, WORDS), (ItemKind.SETTING, WORDS)),
    "an absolute path": ((ItemKind.FILE_PATH, f"/{WORDS}"),),
    "a dot dot segment": ((ItemKind.FILE_PATH, f"{WORDS}/../x"),),
    "a dot dot at the end": ((ItemKind.FILE_PATH, f"{WORDS}/.."),),
    "a dot segment": ((ItemKind.FILE_PATH, f"./{WORDS}"),),
    "a dot at the end": ((ItemKind.FILE_PATH, f"{WORDS}/."),),
    "a folder": ((ItemKind.FILE_PATH, f"{WORDS}/"),),
    "an empty segment": ((ItemKind.FILE_PATH, f"{WORDS}//x"),),
    "two slashes at the end": ((ItemKind.FILE_PATH, f"{WORDS}//"),),
    "only a slash": ((ItemKind.FILE_PATH, "/"),),
    "a dot": ((ItemKind.FILE_PATH, "."),),
}


@pytest.mark.parametrize("items", BAD_LISTS.values(), ids=BAD_LISTS.keys())
def test_rule_30_a_bad_list_of_what_it_may_touch_is_refused_by_name(items):
    assert "what it may touch" in _refusal(WhatItMayTouch, items)


def test_rule_30_a_bad_entry_names_its_kind_and_place():
    items = ((ItemKind.SETTING, "a"), (ItemKind.FILE_PATH, f"{WORDS}/../x"))
    refused = _refusal(WhatItMayTouch, items)
    assert "entry 2" in refused
    assert ItemKind.FILE_PATH.value in refused


def test_rule_30_a_version_over_its_size_is_refused_by_name():
    base = _version()
    over = CONTENT_BYTES + 1 - len(base.encoding().encode())
    restatement = base.restatement + WORDS + "x" * (over - len(WORDS))
    assert "content" in _refusal(_version, restatement=restatement)


def test_rule_30_a_version_at_its_size_is_taken():
    at = "x" * (CONTENT_BYTES - len(_version().encoding().encode()))
    version = _version(restatement=_version().restatement + at)
    assert len(version.encoding().encode()) == CONTENT_BYTES


def test_rule_30_a_good_version_is_taken_as_given():
    version = _version(breaks_asked_for=("The old page goes.",), follow_ups=("Add a filter.",))
    assert version.breaks_asked_for == ("The old page goes.",)
    assert replace(version) == version


# A dependency's name and versions come from a reported fact, from outside SDS. Each is made up and
# distinctive, so a refusal that repeated one would be found.
NAME = "dep-zq31"
OLD = "7.31.4-zq"
NEW = "8.0.0-zq"
NOT_A_FULL_VERSION = {
    "empty": "",
    "a leading v": "v7.31.4-zq",
    "a range": ">=7.31.4-zq",
    "a caret range": "^7.31.4-zq",
    "a leading zero": "07.31.4-zq",
    "non-ASCII digits": "٧.31.4-zq",
    "a trailing newline": "7.31.4-zq\n",
    "no patch number": "7.31-zq",
    "not text": b"7.31.4-zq",
    "none": None,
}


def _refused_dependency(**changed):
    __tracebackhide__ = True
    given = {"name": NAME, "old": OLD, "new": NEW} | changed
    with pytest.raises(ValueError) as refused:
        Dependency(**given)
    message = str(refused.value)
    for value in (NAME, OLD, NEW, "zq", "7.31.4", "dep-"):
        assert value not in message, "the refusal repeats what it refused"
    assert refused.value.__cause__ is None
    assert refused.value.__suppress_context__ or refused.value.__context__ is None
    return message


@pytest.mark.parametrize("name", [*NOT_TEXT, *BLANK, "dep-zq31 \ud800"])
def test_rule_30_a_dependency_s_name_that_isnt_text_is_refused_by_its_name(name):
    assert "a dependency's name" in _refused_dependency(name=name)


@pytest.mark.parametrize("which", ["old", "new"])
@pytest.mark.parametrize("text", NOT_A_FULL_VERSION.values(), ids=NOT_A_FULL_VERSION.keys())
def test_rule_30_a_dependency_s_version_that_isnt_a_full_version_is_refused_by_its_name(
    which, text
):
    expected = f"a dependency's {which} version isn't a full SemVer version"
    assert _refused_dependency(**{which: text}) == expected


def test_rule_30_a_good_dependency_is_taken_as_given():
    dependency = Dependency(name=NAME, old=OLD, new=NEW)
    assert (dependency.name, dependency.old, dependency.new) == (NAME, OLD, NEW)


def test_rule_30_an_unchanged_version_is_taken_here_since_verify_fails_it():
    assert Dependency(name=NAME, old=OLD, new=OLD).new == OLD


@pytest.mark.parametrize("value", [NAME, {"name": NAME, "old": OLD, "new": NEW}, (NAME, OLD, NEW)])
def test_rule_30_a_dependency_that_isnt_its_value_is_refused_by_its_name(value):
    assert "dependency" in _refusal(_version, dependency=value)
