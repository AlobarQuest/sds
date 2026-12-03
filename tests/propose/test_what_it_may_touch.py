"""What a proposal version may touch: its kinds, its paths, and whether an item is covered."""

import pytest

from sds.propose.what_it_may_touch import (
    EntryRefusedError,
    ItemKind,
    UndeclaredKindError,
    WhatItMayTouch,
    entry_of,
    kind_named,
)

FILE, SETTING, DATABASE = ItemKind.FILE_PATH, ItemKind.SETTING, ItemKind.DATABASE

LIST = WhatItMayTouch(
    (
        (FILE, "src/"),
        (FILE, "app/menu.py"),
        (SETTING, "PAGE_SIZE"),
        (DATABASE, "app"),
    )
)


def test_the_kinds_are_the_models_three_examples():
    assert [kind.value for kind in ItemKind] == [
        "a file path in the member",
        "a named setting",
        "a database",
    ]


def test_a_kind_is_read_from_its_value():
    assert [kind_named(kind.value) for kind in ItemKind] == list(ItemKind)


@pytest.mark.parametrize("value", ["file", "FILE_PATH", None, ItemKind.SETTING])
def test_a_value_that_isnt_a_kinds_is_refused(value):
    with pytest.raises(ValueError, match="kind that isn't declared"):
        kind_named(value)


@pytest.mark.parametrize(
    "path",
    ["a", "a/", "a/b.py", "a b/c-d.e f", ".github/", "a/.env", "...", "a/..b", "a\\..\\b"],
)
def test_a_relative_path_with_no_empty_dot_or_dot_dot_segment_is_taken(path):
    assert WhatItMayTouch(((FILE, path),)).items == ((FILE, path),)


@pytest.mark.parametrize("path", ["src/a.py", "src/b/c.py", "src/b/", "src/"])
def test_a_folder_covers_itself_and_what_is_under_it(path):
    assert LIST.covers(FILE, path) is True


@pytest.mark.parametrize("path", ["srcx/a.py", "src", "app/menu.pyc", "app/menu.py/", "app/"])
def test_a_folder_covers_only_by_its_slash_and_a_file_covers_only_itself(path):
    assert LIST.covers(FILE, path) is False


def test_a_file_covers_itself():
    assert LIST.covers(FILE, "app/menu.py") is True


def test_a_setting_or_a_database_covers_only_its_own_name_of_its_own_kind():
    assert LIST.covers(SETTING, "PAGE_SIZE") is True
    assert LIST.covers(DATABASE, "app") is True
    assert LIST.covers(SETTING, "page_size") is False
    assert LIST.covers(DATABASE, "PAGE_SIZE") is False
    assert LIST.covers(SETTING, "app") is False


def test_a_path_is_never_covered_as_a_setting():
    assert LIST.covers(SETTING, "src/a.py") is False


@pytest.mark.parametrize("path", ["src/../etc/passwd", "/src/a.py", "src//a.py", "./src/a.py"])
def test_a_query_the_list_would_refuse_is_refused_not_answered(path):
    with pytest.raises(ValueError, match="what is asked about"):
        LIST.covers(FILE, path)


@pytest.mark.parametrize(("kind", "item"), [("setting", "PAGE_SIZE"), (SETTING, " "), (SETTING, 1)])
def test_a_query_of_no_kind_or_no_item_is_refused(kind, item):
    with pytest.raises(ValueError, match="what is asked about"):
        LIST.covers(kind, item)


def test_a_file_and_a_folder_of_one_name_and_a_path_under_a_folder_are_kept():
    items = ((FILE, "a"), (FILE, "a/"), (FILE, "a/b"), (SETTING, "a"), (DATABASE, "a"))
    assert WhatItMayTouch(items).items == items


def test_the_order_given_is_kept():
    items = ((DATABASE, "app"), (FILE, "a"))
    assert WhatItMayTouch(items).items == items
    assert WhatItMayTouch(items) != WhatItMayTouch(items[::-1])


@pytest.mark.parametrize("kind", ItemKind)
def test_an_entry_is_read_from_its_kinds_value_and_its_item(kind):
    assert entry_of([kind.value, "app/"]) == (kind, "app/")


@pytest.mark.parametrize(
    "value",
    [
        None,
        "app/",
        ("a database", "x"),
        ["a database"],
        ["a database", "x", "y"],
        ["a database", 7],
        [7, "x"],
    ],
)
def test_a_value_that_isnt_a_kind_and_an_item_is_refused_as_not_an_entry(value):
    with pytest.raises(EntryRefusedError, match="isn't a kind and an item") as refused:
        entry_of(value)
    assert type(refused.value) is EntryRefusedError


def test_an_entry_of_a_kind_that_isnt_declared_is_refused_as_such():
    with pytest.raises(UndeclaredKindError, match="kind that isn't declared") as refused:
        entry_of(["a made-up kind", "x"])
    assert "made-up" not in str(refused.value)
