"""Whether two rounds' line-by-line changes are the same change: the same, different, or couldn't
check."""

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import HUNK, FileChange
from sds.modules.github.same_change import (
    COPIED,
    NO_FILES,
    NOT_READ,
    Compared,
    SameChange,
    compare,
)

# A path and a patch line no reason would hold by chance, so finding one in a reason shows a leak.
DISTINCTIVE = "src/zz-distinctive-made-up-path.py"
DISTINCTIVE_LINE = "+zz_distinctive_made_up_line = 1"
LINES = (HUNK, " kept = 1", "-gone = 2", "+come = 2", HUNK, " also_kept = 3", "+added = 4")
MENU = FileChange("modified", "app/menu.py", None, LINES)
MOVED = FileChange("renamed", "app/carte.py", "app/menu_old.py", (HUNK, " a = 1", "+b = 2"))


def read(*files, asked="the lines a round changed"):
    return GitHubAnswer(asked, Read.THE_ANSWER, tuple(files))


def changed(change=MENU, **fields):
    """`change` with `fields` replaced."""
    return FileChange(**({**change.__dict__} | fields))


def test_equal_reads_are_the_same():
    assert compare(read(MENU, MOVED), read(MENU, MOVED)) == SameChange(Compared.THE_SAME)


def test_what_each_read_was_asked_doesnt_count():
    accepted = read(MENU, asked="the lines round 1 changed")
    rebuilt = read(MENU, asked="the lines round 2 changed")
    assert compare(accepted, rebuilt).answer is Compared.THE_SAME


DIFFERENT = {
    "a different added line": changed(lines=(*LINES[:-1], "+added = 5")),
    "a different removed line": changed(lines=(*LINES[:2], "-gone = 3", *LINES[3:])),
    "a different context line": changed(lines=(LINES[0], " kept = 9", *LINES[2:])),
    "a hunk marker in another place": changed(lines=(*LINES[:4], " also_kept = 3", HUNK, LINES[6])),
    "the same added lines in another hunk": changed(
        lines=(HUNK, " kept = 1", "-gone = 2", "+come = 2", "+added = 4", HUNK, " also_kept = 3")
    ),
    "a line fewer": changed(lines=LINES[:-1]),
    "a different status": changed(status="changed"),
    "a different path": changed(path="app/carte.py"),
}


@pytest.mark.parametrize("rebuilt", DIFFERENT.values(), ids=DIFFERENT.keys())
def test_a_change_to_any_part_of_a_file_reads_different(rebuilt):
    assert compare(read(MENU), read(rebuilt)) == SameChange(Compared.DIFFERENT)
    assert compare(read(rebuilt), read(MENU)) == SameChange(Compared.DIFFERENT)


def test_a_different_rename_source_reads_different():
    rebuilt = changed(MOVED, previous_path="app/menu_older.py")
    assert compare(read(MOVED), read(rebuilt)).answer is Compared.DIFFERENT


def test_an_extra_file_reads_different():
    assert compare(read(MENU), read(MENU, MOVED)).answer is Compared.DIFFERENT
    assert compare(read(MENU, MOVED), read(MENU)).answer is Compared.DIFFERENT


def test_the_same_lines_in_another_file_read_different():
    assert compare(read(MENU), read(changed(path="app/other.py"))).answer is Compared.DIFFERENT


COPY = FileChange("copied", "app/menu_copy.py", None, (HUNK, "+a = 1"))


@pytest.mark.parametrize(
    ("accepted", "rebuilt"),
    [
        (read(MENU, COPY), read(MENU, COPY)),
        (read(MENU, COPY), read(MENU)),
        (read(MENU), read(MENU, COPY)),
    ],
    ids=["on both sides", "in the accepted round", "in the rebuilt round"],
)
def test_a_copied_file_on_either_side_is_couldnt_check(accepted, rebuilt):
    assert compare(accepted, rebuilt) == SameChange(Compared.COULDNT_CHECK, COPIED)


@pytest.mark.parametrize(
    ("accepted", "rebuilt"),
    [(read(), read()), (read(), read(MENU)), (read(MENU), read())],
    ids=["on both sides", "in the accepted round", "in the rebuilt round"],
)
def test_a_read_of_no_files_on_either_side_is_couldnt_check(accepted, rebuilt):
    assert compare(accepted, rebuilt) == SameChange(Compared.COULDNT_CHECK, NO_FILES)


UNREAD = {
    "couldn't check": GitHubAnswer(
        f"the lines changed in {DISTINCTIVE}",
        Read.COULDNT_CHECK,
        reason=f"GitHub said {DISTINCTIVE_LINE}",
    ),
    "not there": GitHubAnswer(f"the lines changed in {DISTINCTIVE}", Read.NOT_THERE),
}


@pytest.mark.parametrize("unread", UNREAD.values(), ids=UNREAD.keys())
def test_a_read_that_isnt_the_answer_on_either_side_is_couldnt_check(unread):
    for accepted, rebuilt in ((unread, read(MENU)), (read(MENU), unread), (unread, unread)):
        assert compare(accepted, rebuilt) == SameChange(Compared.COULDNT_CHECK, NOT_READ)


def test_a_read_that_isnt_the_answer_outranks_a_copied_file_and_no_files():
    unread = UNREAD["couldn't check"]
    assert compare(unread, read(COPY)).reason == NOT_READ
    assert compare(read(), unread).reason == NOT_READ


def test_each_reason_is_its_own_and_never_repeats_a_path_or_a_line():
    assert len({NOT_READ, COPIED, NO_FILES}) == 3
    leaky = FileChange("copied", DISTINCTIVE, None, (HUNK, DISTINCTIVE_LINE))
    reasons = {
        compare(UNREAD["couldn't check"], read(leaky)).reason,
        compare(read(leaky), read(leaky)).reason,
        compare(read(), read(leaky)).reason,
    }
    for reason in reasons:
        assert DISTINCTIVE not in reason
        assert DISTINCTIVE_LINE not in reason


def test_only_couldnt_check_gives_a_reason():
    with pytest.raises(ValueError):
        SameChange(Compared.COULDNT_CHECK)
    with pytest.raises(ValueError):
        SameChange(Compared.THE_SAME, "a reason")
    with pytest.raises(ValueError):
        SameChange("the same")


def test_an_answer_isnt_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(Compared.THE_SAME)
    with pytest.raises(TypeError):
        bool(SameChange(Compared.THE_SAME))
