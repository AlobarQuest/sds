"""Verify's check that a candidate touches only the files its proposal version may touch."""

from typing import Any

import pytest

from sds.checks.result import Answer
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.verify.touched_files import CHECK, check_touched_files

FILE, SETTING, DATABASE = ItemKind.FILE_PATH, ItemKind.SETTING, ItemKind.DATABASE

APPROVED = WhatItMayTouch(
    (
        (FILE, "app/menu.py"),
        (FILE, "app/old_name.py"),
        (SETTING, "PAGE_SIZE"),
        (DATABASE, "app"),
    )
)

# Distinctive, so a test can show it never appears in a result.
OFF_LIST = "zz-off-list-marker/q7.py"
REFUSED = "/zz-refused-marker/q8.py"


def fields(result):
    return (result.check, result.reason, result.examined, *result.notes)


def test_every_touched_path_covered_passes():
    result = check_touched_files(APPROVED, {"app/menu.py", "app/old_name.py"})
    assert result.answer is Answer.PASSED
    assert result.check == CHECK
    assert result.examined == "2 touched paths, against 2 approved file paths"


def test_a_tuple_of_touched_paths_is_taken():
    result = check_touched_files(APPROVED, ("app/menu.py",))
    assert result.answer is Answer.PASSED
    assert result.examined == "1 touched paths, against 2 approved file paths"


def test_a_path_given_twice_is_counted_once():
    result = check_touched_files(APPROVED, ("app/menu.py", "app/menu.py"))
    assert result.examined == "1 touched paths, against 2 approved file paths"


def test_one_path_off_the_list_fails_with_the_count():
    result = check_touched_files(APPROVED, {"app/menu.py", OFF_LIST})
    assert result.answer is Answer.FAILED
    assert result.reason == "touched paths that aren't on what it may touch: 1"
    assert result.examined == "2 touched paths, against 2 approved file paths"


def test_every_path_off_the_list_is_counted():
    result = check_touched_files(APPROVED, {OFF_LIST, "zz/a.py", "zz/b.py"})
    assert result.answer is Answer.FAILED
    assert result.reason == "touched paths that aren't on what it may touch: 3"


@pytest.mark.parametrize(
    "path",
    [REFUSED, "app/", "app/./menu.py", "app/../menu.py", "app//menu.py", " ", "", "app/\ud800.py"],
)
def test_a_path_covers_refuses_is_couldnt_check(path):
    result = check_touched_files(APPROVED, {"app/menu.py", path})
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason == "touched paths that what it may touch refuses to compare: 1"
    assert result.examined == "2 touched paths, against 2 approved file paths"


def test_no_touched_path_is_couldnt_check():
    for touched in (set(), ()):
        result = check_touched_files(APPROVED, touched)
        assert result.answer is Answer.COULDNT_CHECK
        assert result.reason == "the candidate touches no file"
        assert result.examined == "0 touched paths, against 2 approved file paths"


def test_an_off_list_path_outranks_a_refused_one():
    result = check_touched_files(APPROVED, {OFF_LIST, REFUSED, "app/menu.py"})
    assert result.answer is Answer.FAILED
    assert result.reason == (
        "touched paths that aren't on what it may touch: 1; "
        "touched paths that what it may touch refuses to compare: 1"
    )


def test_a_list_of_only_settings_and_databases_fails_any_file():
    approved = WhatItMayTouch(((SETTING, "app/menu.py"), (DATABASE, "app/menu.py")))
    result = check_touched_files(approved, {"app/menu.py"})
    assert result.answer is Answer.FAILED
    assert result.reason == "touched paths that aren't on what it may touch: 1"
    assert result.examined == "1 touched paths, against 0 approved file paths"


def test_a_setting_named_like_a_path_doesnt_cover_it():
    result = check_touched_files(APPROVED, {"PAGE_SIZE"})
    assert result.answer is Answer.FAILED


@pytest.mark.parametrize(
    "touched", [{OFF_LIST}, {REFUSED}, {OFF_LIST, REFUSED}, {"app/menu.py", OFF_LIST}]
)
def test_no_path_appears_in_the_result(touched):
    result = check_touched_files(APPROVED, touched)
    for field in fields(result):
        assert "zz-" not in field
        for path in touched:
            assert path not in field


@pytest.mark.parametrize(
    "touched", [["app/menu.py"], "app/menu.py", {"app/menu.py": 1}, None, ("app/menu.py", 3)]
)
def test_touched_paths_that_arent_a_set_or_tuple_of_texts_are_refused(touched):
    with pytest.raises(ValueError, match="a set or tuple of texts"):
        check_touched_files(APPROVED, touched)


@pytest.mark.parametrize("not_a_set", [[OFF_LIST], (OFF_LIST, 3)])
def test_a_refusal_doesnt_repeat_the_touched_paths(not_a_set: Any):
    with pytest.raises(ValueError) as refused:
        check_touched_files(APPROVED, not_a_set)
    assert "zz-" not in str(refused.value)


def test_approved_that_isnt_what_it_may_touch_is_refused():
    not_the_list: Any = ((FILE, "app/menu.py"),)
    with pytest.raises(ValueError, match="what it may touch"):
        check_touched_files(not_the_list, {"app/menu.py"})
