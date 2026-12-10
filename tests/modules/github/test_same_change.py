"""Whether two rounds' line-by-line changes and file modes are the same change: the same,
different, or couldn't check."""

import pytest

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import HUNK, FileChange, FileMode
from sds.modules.github.same_change import (
    COPIED,
    MODES_NOT_READ,
    NO_FILES,
    NOT_READ,
    TREE_DISAGREES,
    UNCOVERED,
    Compared,
    Round,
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


def modes(*pairs, asked="the modes of files at a round's commit"):
    """A modes read giving each (path, mode) pair; a mode of None is a path not in the tree."""
    found = tuple(FileMode(path, mode) for path, mode in sorted(pairs))
    return GitHubAnswer(asked, Read.THE_ANSWER, found)


# Every path these tests change, each an ordinary file, so equal reads of these have equal modes.
EVERY_PATH = ("app/menu.py", "app/carte.py", "app/menu_copy.py", "app/other.py")
MODES = modes(*((path, "100644") for path in EVERY_PATH))


def same_change(accepted, rebuilt, accepted_modes=MODES, rebuilt_modes=MODES):
    """The comparison of two rounds' line-by-line reads, each with its modes read."""
    return compare(Round(accepted, accepted_modes), Round(rebuilt, rebuilt_modes))


def changed(change=MENU, **fields):
    """`change` with `fields` replaced."""
    return FileChange(**({**change.__dict__} | fields))


def test_equal_reads_are_the_same():
    assert same_change(read(MENU, MOVED), read(MENU, MOVED)) == SameChange(Compared.THE_SAME)


def test_what_each_read_was_asked_doesnt_count():
    accepted = read(MENU, asked="the lines round 1 changed")
    rebuilt = read(MENU, asked="the lines round 2 changed")
    assert same_change(accepted, rebuilt).answer is Compared.THE_SAME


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
    assert same_change(read(MENU), read(rebuilt)) == SameChange(Compared.DIFFERENT)
    assert same_change(read(rebuilt), read(MENU)) == SameChange(Compared.DIFFERENT)


def test_a_different_rename_source_reads_different():
    rebuilt = changed(MOVED, previous_path="app/menu_older.py")
    assert same_change(read(MOVED), read(rebuilt)).answer is Compared.DIFFERENT


def test_an_extra_file_reads_different():
    assert same_change(read(MENU), read(MENU, MOVED)).answer is Compared.DIFFERENT
    assert same_change(read(MENU, MOVED), read(MENU)).answer is Compared.DIFFERENT


def test_the_same_lines_in_another_file_read_different():
    assert same_change(read(MENU), read(changed(path="app/other.py"))).answer is Compared.DIFFERENT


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
    assert same_change(accepted, rebuilt) == SameChange(Compared.COULDNT_CHECK, COPIED)


@pytest.mark.parametrize(
    ("accepted", "rebuilt"),
    [(read(), read()), (read(), read(MENU)), (read(MENU), read())],
    ids=["on both sides", "in the accepted round", "in the rebuilt round"],
)
def test_a_read_of_no_files_on_either_side_is_couldnt_check(accepted, rebuilt):
    assert same_change(accepted, rebuilt) == SameChange(Compared.COULDNT_CHECK, NO_FILES)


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
        assert same_change(accepted, rebuilt) == SameChange(Compared.COULDNT_CHECK, NOT_READ)


def test_a_read_that_isnt_the_answer_outranks_a_copied_file_and_no_files():
    unread = UNREAD["couldn't check"]
    assert same_change(unread, read(COPY)).reason == NOT_READ
    assert same_change(read(), unread).reason == NOT_READ


def test_each_reason_is_its_own_and_never_repeats_a_path_or_a_line():
    assert len({NOT_READ, COPIED, NO_FILES}) == 3
    leaky = FileChange("copied", DISTINCTIVE, None, (HUNK, DISTINCTIVE_LINE))
    reasons = {
        same_change(UNREAD["couldn't check"], read(leaky)).reason,
        same_change(read(leaky), read(leaky)).reason,
        same_change(read(), read(leaky)).reason,
    }
    for reason in reasons:
        assert DISTINCTIVE not in reason
        assert DISTINCTIVE_LINE not in reason


def test_only_couldnt_check_gives_a_reason():
    with pytest.raises(ValueError):
        SameChange(Compared.COULDNT_CHECK)
    with pytest.raises(ValueError):
        SameChange(Compared.THE_SAME, "a reason")


def test_an_answer_isnt_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(Compared.THE_SAME)
    with pytest.raises(TypeError):
        bool(SameChange(Compared.THE_SAME))


# A file's mode is part of the same change (D-139): each round's mode at its own candidate commit.
GONE = FileChange("removed", "app/gone.py", None, (HUNK, "-gone = 1"))


def test_the_same_lines_with_a_mode_that_differs_read_different():
    executable = modes(("app/menu.py", "100755"))
    ordinary = modes(("app/menu.py", "100644"))
    assert same_change(read(MENU), read(MENU), ordinary, executable) == SameChange(
        Compared.DIFFERENT
    )
    assert same_change(read(MENU), read(MENU), executable, ordinary).answer is Compared.DIFFERENT


def test_equal_modes_are_the_same_whatever_each_read_was_asked():
    accepted = modes(("app/menu.py", "100755"), asked="the modes at round 1")
    rebuilt = modes(("app/menu.py", "100755"), asked="the modes at round 2")
    assert same_change(read(MENU), read(MENU), accepted, rebuilt).answer is Compared.THE_SAME


def test_a_renamed_files_mode_is_its_new_paths():
    accepted = modes(("app/carte.py", "100644"))
    rebuilt = modes(("app/carte.py", "100755"))
    assert same_change(read(MOVED), read(MOVED), accepted, rebuilt).answer is Compared.DIFFERENT


def test_a_file_both_rounds_removed_has_no_mode_in_either_and_is_the_same():
    gone = modes(("app/gone.py", None), ("app/menu.py", "100644"))
    assert same_change(read(MENU, GONE), read(MENU, GONE), gone, gone) == SameChange(
        Compared.THE_SAME
    )


def test_a_mode_for_a_file_neither_round_changed_doesnt_count():
    accepted = modes(("app/menu.py", "100644"), ("app/other.py", "100644"))
    rebuilt = modes(("app/menu.py", "100644"), ("app/other.py", "100755"))
    assert same_change(read(MENU), read(MENU), accepted, rebuilt).answer is Compared.THE_SAME


def test_a_file_only_the_other_round_changed_missing_from_a_tree_is_couldnt_check():
    """Every file either round changed has a mode at each round's commit, unless that round
    removed it."""
    accepted = modes(("app/menu.py", "100644"), ("app/other.py", None))
    other = changed(path="app/other.py")
    assert same_change(read(MENU), read(MENU, other), accepted) == SameChange(
        Compared.COULDNT_CHECK, TREE_DISAGREES
    )


# Each: a round's lines, a modes read that disagrees with them, and one that agrees.
TREE_MISMATCH = {
    "a changed file missing from its round's tree": (
        read(MENU),
        modes(("app/menu.py", None)),
        MODES,
    ),
    "a removed file still in its round's tree": (
        read(MENU, GONE),
        modes(("app/menu.py", "100644"), ("app/gone.py", "100644")),
        modes(("app/menu.py", "100644"), ("app/gone.py", None)),
    ),
}


@pytest.mark.parametrize(
    ("lines", "disagreeing", "agreeing"), TREE_MISMATCH.values(), ids=TREE_MISMATCH.keys()
)
def test_a_tree_that_disagrees_with_its_rounds_changes_is_couldnt_check(
    lines, disagreeing, agreeing
):
    assert same_change(lines, lines, agreeing, agreeing).answer is Compared.THE_SAME
    assert same_change(lines, lines, disagreeing, agreeing) == SameChange(
        Compared.COULDNT_CHECK, TREE_DISAGREES
    )
    assert same_change(lines, lines, agreeing, disagreeing) == SameChange(
        Compared.COULDNT_CHECK, TREE_DISAGREES
    )


def test_a_file_a_round_changed_missing_from_its_tree_is_couldnt_check_even_when_lines_differ():
    """Each round's own files are checked, not only the rebuilt round's."""
    missing = modes(("app/menu.py", "100644"), ("app/carte.py", None))
    assert same_change(read(MENU, MOVED), read(MENU), missing, MODES) == SameChange(
        Compared.COULDNT_CHECK, TREE_DISAGREES
    )
    assert same_change(read(MENU), read(MENU, MOVED), MODES, missing) == SameChange(
        Compared.COULDNT_CHECK, TREE_DISAGREES
    )


def test_a_modes_read_that_doesnt_cover_a_changed_file_is_couldnt_check():
    """A path the read wasn't asked about isn't a path missing from the tree."""
    menu_only = modes(("app/menu.py", "100644"))
    for accepted, rebuilt in ((menu_only, MODES), (MODES, menu_only)):
        assert same_change(read(MENU), read(MENU, MOVED), accepted, rebuilt) == SameChange(
            Compared.COULDNT_CHECK, UNCOVERED
        )


UNREAD_MODES = {
    "couldn't check": GitHubAnswer(
        f"the modes at {DISTINCTIVE}", Read.COULDNT_CHECK, reason=f"GitHub said {DISTINCTIVE}"
    ),
    "not there": GitHubAnswer(f"the modes at {DISTINCTIVE}", Read.NOT_THERE),
}


@pytest.mark.parametrize("unread", UNREAD_MODES.values(), ids=UNREAD_MODES.keys())
def test_a_modes_read_that_isnt_the_answer_on_either_side_is_couldnt_check(unread):
    for accepted, rebuilt in ((unread, MODES), (MODES, unread), (unread, unread)):
        assert same_change(read(MENU), read(MENU), accepted, rebuilt) == SameChange(
            Compared.COULDNT_CHECK, MODES_NOT_READ
        )


@pytest.mark.parametrize("unread", UNREAD_MODES.values(), ids=UNREAD_MODES.keys())
def test_a_modes_read_that_isnt_the_answer_is_couldnt_check_even_when_the_lines_differ(unread):
    for accepted, rebuilt in ((unread, MODES), (MODES, unread)):
        assert same_change(read(MENU), read(MOVED), accepted, rebuilt) == SameChange(
            Compared.COULDNT_CHECK, MODES_NOT_READ
        )


def test_a_modes_read_that_isnt_the_answer_outranks_a_copied_file_and_no_files():
    unread = UNREAD_MODES["couldn't check"]
    assert same_change(read(COPY), read(COPY), unread).reason == MODES_NOT_READ
    assert same_change(read(), read(), MODES, unread).reason == MODES_NOT_READ


def test_a_lines_read_that_isnt_the_answer_outranks_a_modes_read():
    assert (
        same_change(UNREAD["couldn't check"], read(MENU), UNREAD_MODES["couldn't check"]).reason
        == NOT_READ
    )


def test_the_new_reasons_are_each_their_own_and_never_repeat_a_path_or_a_mode():
    reasons = {NOT_READ, COPIED, NO_FILES, MODES_NOT_READ, UNCOVERED, TREE_DISAGREES}
    assert len(reasons) == 6
    leaky = FileChange("modified", DISTINCTIVE, None, (HUNK, DISTINCTIVE_LINE))
    found = (
        same_change(read(leaky), read(leaky), UNREAD_MODES["couldn't check"]).reason,
        same_change(read(leaky), read(leaky)).reason,
        same_change(
            read(leaky), read(leaky), modes((DISTINCTIVE, None)), modes((DISTINCTIVE, "100644"))
        ).reason,
    )
    assert set(found) == {MODES_NOT_READ, UNCOVERED, TREE_DISAGREES}
    for reason in found:
        assert DISTINCTIVE not in reason
        assert "100644" not in reason
