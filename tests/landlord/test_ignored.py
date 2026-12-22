"""Which untracked paths git ignores, by the `.gitignore` files the launch holds."""

import time

import pytest

from sds.landlord.ignore_pattern import LONGEST_PATTERN, read_pattern
from sds.landlord.ignored import MOST_PATTERNS, Ignored
from sds.landlord.vendors import VendorFailed


def never_late():
    """The time check of a read-out with time left."""


ROOT = """
# a comment
node_modules/
*.log
!keep.log
/build
docs/**/*.tmp
\\#hash
trailing\\ 
"""


@pytest.mark.parametrize(
    ("path", "ignored"),
    [
        ("node_modules/a.js", True),
        ("src/node_modules/b/c.js", True),
        ("node_modules", False),
        ("debug.log", True),
        ("deep/down/debug.log", True),
        ("keep.log", False),
        ("build/out.js", True),
        ("src/build/out.js", False),
        ("docs/a/b/c.tmp", True),
        ("docs/c.tmp", True),
        ("other/c.tmp", False),
        ("#hash", True),
        ("trailing ", True),
        ("src/app.py", False),
    ],
)
def test_a_root_gitignore_is_read_as_git_reads_it(path, ignored):
    assert Ignored({"": ROOT}, never_late)(path) is ignored


def test_a_deeper_gitignore_applies_below_its_folder_and_after_the_root(tmp_path):
    ignored = Ignored({"": "*.gen\n", "src": "!keep.gen\nlocal/\n"}, never_late)
    assert ignored("a.gen") is True
    assert ignored("src/keep.gen") is False
    assert ignored("keep.gen") is True
    assert ignored("src/local/x.py") is True
    assert ignored("local/x.py") is False


def test_a_path_under_an_ignored_folder_cant_be_taken_back():
    assert Ignored({"": "cache/\n!cache/keep.txt\n"}, never_late)("cache/keep.txt") is True


def test_character_classes_and_question_marks_match_one_character():
    ignored = Ignored({"": "file[0-9].txt\nfile?.md\n[!a]*.cfg\n"}, never_late)
    assert [ignored(p) for p in ("file1.txt", "fileX.txt", "fileA.md", "b.cfg", "a.cfg")] == [
        True,
        False,
        True,
        True,
        False,
    ]


@pytest.mark.parametrize(
    ("pattern", "matching", "not_matching"),
    [
        ("a*b*c", "a-b-b-c", "a-c-b"),
        ("*a*ab", "xaab", "xab-"),
        ("[]x]y", "]y", "yy"),
        ("[a/]z", "az", "bz"),
        ("[^a-c-]", "d", "-"),
        ("v[[:digit:]_]", "v7", "vx"),
        ("[\\]]", "]", "\\"),
        ("\\*", "*", "a"),
        ("a/**/b", "a/x/y/b", "x/a/b"),
        ("a/**", "a/x/y", "a"),
        ("a\\/**", "a/x/y", "a"),
        ("**/a/*/b", "x/a/y/b", "a/b"),
        ("/top", "top", "x/top"),
        ("two\\\\ ", "two\\", "two"),
        ("windows\r", "windows", "window"),
    ],
)
def test_a_pattern_matches_as_gits_does(pattern, matching, not_matching):
    ignored = Ignored({"": pattern + "\n"}, never_late)
    assert (ignored(matching), ignored(not_matching)) == (True, False)


def test_an_unreadable_pattern_in_an_ignored_folder_is_never_read():
    ignored = Ignored({"": "vendor/\n", "vendor": "[z-a]\n"}, never_late)
    assert ignored("vendor/x") is True


def test_patterns_past_the_most_cant_be_read():
    with pytest.raises(VendorFailed, match="more than 20000 patterns"):
        Ignored({"": "a\n" * (MOST_PATTERNS + 1)}, never_late)("b")


def test_the_time_limit_is_checked_before_each_pattern():
    checked = []
    Ignored({"": "a\n" * 50}, lambda: checked.append(1))("b")
    assert len(checked) >= 100


@pytest.mark.parametrize(
    ("part", "name"), [("*a", "a"), ("*[!b]", "a"), ("*a*", "a"), ("**/a/", "a/"), (" ", " ")]
)
def test_the_longest_pattern_and_path_match_in_linear_time(part, name):
    pattern = (part * LONGEST_PATTERN)[: LONGEST_PATTERN - 1] + "b"
    names = (name * LONGEST_PATTERN)[: LONGEST_PATTERN - 1].rstrip("/").split("/")
    began = time.monotonic()
    read = read_pattern(pattern)
    assert read is not None and read.matches(names, is_folder=False) is False
    assert time.monotonic() - began < 5
