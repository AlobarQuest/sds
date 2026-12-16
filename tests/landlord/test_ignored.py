"""Which untracked paths git ignores, by the `.gitignore` files the launch holds."""

import pytest

from sds.landlord.ignored import Ignored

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
    assert Ignored({"": ROOT})(path) is ignored


def test_a_deeper_gitignore_applies_below_its_folder_and_after_the_root(tmp_path):
    ignored = Ignored({"": "*.gen\n", "src": "!keep.gen\nlocal/\n"})
    assert ignored("a.gen") is True
    assert ignored("src/keep.gen") is False
    assert ignored("keep.gen") is True
    assert ignored("src/local/x.py") is True
    assert ignored("local/x.py") is False


def test_a_path_under_an_ignored_folder_cant_be_taken_back():
    assert Ignored({"": "cache/\n!cache/keep.txt\n"})("cache/keep.txt") is True


def test_character_classes_and_question_marks_match_one_character():
    ignored = Ignored({"": "file[0-9].txt\nfile?.md\n[!a]*.cfg\n"})
    assert [ignored(p) for p in ("file1.txt", "fileX.txt", "fileA.md", "b.cfg", "a.cfg")] == [
        True,
        False,
        True,
        True,
        False,
    ]
