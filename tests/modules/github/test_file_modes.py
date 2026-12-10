"""Each asked file's mode at one commit, read from GitHub's tree for that commit."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import Read
from sds.modules.github.reader import TREE_MODES, FileMode

COMMIT = "a" * 40
TREE = "b" * 40
OTHER = "c" * 40
# A path no reason would hold by chance, so finding one in a reason shows a leak.
DISTINCTIVE = "src/zz-distinctive-made-up-path.py"
NOT_TREE_DISTINCTIVE = "zz-distinctive-made-up-mode"


@pytest.fixture
def on_tree(github, made):
    """Answers COMMIT with its tree TREE, and TREE with `body`."""

    def answer(body, commit_body=None):
        commit_body = commit_body or made.commit_with_tree(COMMIT, TREE)
        github.on(f"{made.REPO}/commits/{COMMIT}", commit_body)
        github.on(f"{made.REPO}/git/trees/{TREE}", body, recursive=1)

    return answer


def test_each_asked_path_is_given_its_mode_sorted_by_path(reader, on_tree, made):
    on_tree(
        made.tree(
            TREE,
            made.entry("app", "040000", "tree"),
            made.entry("app/run.sh", "100755"),
            made.entry("app/menu.py"),
            made.entry("app/link", "120000"),
            made.entry("vendor/lib", "160000", "commit"),
        )
    )
    answer = reader.file_modes(COMMIT, ["vendor/lib", "app/run.sh", "app/menu.py", "app/link"])
    assert answer.answer is Read.THE_ANSWER
    assert answer.asked == f"the modes of files at {COMMIT}"
    assert answer.value == (
        FileMode("app/link", "120000"),
        FileMode("app/menu.py", "100644"),
        FileMode("app/run.sh", "100755"),
        FileMode("vendor/lib", "160000"),
    )


def test_only_the_asked_paths_are_given(reader, on_tree, made):
    on_tree(made.tree(TREE, made.entry("a.py"), made.entry("b.py", "100755")))
    assert reader.file_modes(COMMIT, ["b.py"]).value == (FileMode("b.py", "100755"),)


def test_a_path_not_in_the_tree_is_given_no_mode(reader, on_tree, made):
    on_tree(made.tree(TREE, made.entry("a.py")))
    answer = reader.file_modes(COMMIT, ["a.py", "gone.py"])
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == (FileMode("a.py", "100644"), FileMode("gone.py", None))


def test_no_paths_asked_gives_no_modes(reader, on_tree, made):
    on_tree(made.tree(TREE, made.entry("a.py")))
    answer = reader.file_modes(COMMIT, [])
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == ()


def test_the_reads_are_the_commit_then_its_tree_in_full(reader, on_tree, github, made):
    on_tree(made.tree(TREE, made.entry("a.py")))
    reader.file_modes(COMMIT, ["a.py"])
    first, second = github.sent
    assert (first.method, first.path, first.query) == ("GET", f"{made.REPO}/commits/{COMMIT}", {})
    assert (second.method, second.path, second.query) == (
        "GET",
        f"{made.REPO}/git/trees/{TREE}",
        {"recursive": "1"},
    )


def test_gits_modes_are_the_five_a_tree_entry_has():
    assert frozenset({"100644", "100755", "120000", "160000", "040000"}) == TREE_MODES


ENTRY = {"path": DISTINCTIVE, "mode": "100644", "type": "blob"}
BAD_TREES = {
    "a truncated tree": (
        {"sha": TREE, "tree": [ENTRY], "truncated": True},
        "GitHub's tree was cut short, and may leave files out",
    ),
    "no truncated flag": (
        {"sha": TREE, "tree": [ENTRY]},
        "GitHub's reply has no truncated",
    ),
    "a truncated flag that isn't true or false": (
        {"sha": TREE, "tree": [ENTRY], "truncated": "false"},
        "GitHub's truncated isn't true or false",
    ),
    "another tree's sha": (
        {"sha": OTHER, "tree": [ENTRY], "truncated": False},
        "GitHub answered for another tree",
    ),
    "an unknown mode": (
        {"sha": TREE, "tree": [ENTRY | {"mode": NOT_TREE_DISTINCTIVE}], "truncated": False},
        "GitHub's mode isn't one it documents",
    ),
    "a mode that isn't text": (
        {"sha": TREE, "tree": [ENTRY | {"mode": 100644}], "truncated": False},
        "GitHub's mode isn't one it documents",
    ),
    "a path twice": (
        {"sha": TREE, "tree": [ENTRY, ENTRY | {"mode": "100755"}], "truncated": False},
        "GitHub's tree lists a path twice",
    ),
    "an entry without a path": (
        {"sha": TREE, "tree": [{"mode": "100644", "type": "blob"}], "truncated": False},
        "GitHub's reply has no path",
    ),
    "an entry whose type isn't text": (
        {"sha": TREE, "tree": [ENTRY | {"type": None}], "truncated": False},
        "GitHub's type isn't text",
    ),
    "an entry that isn't an object": (
        {"sha": TREE, "tree": [DISTINCTIVE], "truncated": False},
        "GitHub's reply has no path",
    ),
    "entries that aren't a list": (
        {"sha": TREE, "tree": {DISTINCTIVE: ENTRY}, "truncated": False},
        "GitHub's tree isn't a list",
    ),
}


@pytest.mark.parametrize(("body", "reason"), BAD_TREES.values(), ids=BAD_TREES.keys())
def test_a_tree_that_cant_be_trusted_is_couldnt_check(reader, on_tree, body, reason):
    on_tree(body)
    answer = reader.file_modes(COMMIT, [DISTINCTIVE])
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert answer.reason == reason
    assert DISTINCTIVE not in answer.reason
    assert NOT_TREE_DISTINCTIVE not in answer.reason


BAD_COMMITS = {
    "another commit's sha": (
        {"sha": OTHER, "commit": {"tree": {"sha": TREE}}},
        "GitHub answered for another commit",
    ),
    "no tree": ({"sha": COMMIT, "commit": {}}, "GitHub's reply has no tree"),
    "a tree sha that isn't a commit's shape": (
        {"sha": COMMIT, "commit": {"tree": {"sha": DISTINCTIVE}}},
        "GitHub's sha isn't a commit",
    ),
}


@pytest.mark.parametrize(("body", "reason"), BAD_COMMITS.values(), ids=BAD_COMMITS.keys())
def test_a_commit_reply_that_cant_be_trusted_is_couldnt_check(
    reader, on_tree, made, github, body, reason
):
    on_tree(made.tree(TREE, made.entry(DISTINCTIVE)), commit_body=body)
    answer = reader.file_modes(COMMIT, [DISTINCTIVE])
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == reason
    assert DISTINCTIVE not in answer.reason
    assert len(github.sent) == 1


def test_a_commit_github_doesnt_show_is_couldnt_check_never_not_there(reader):
    answer = reader.file_modes(COMMIT, [DISTINCTIVE])
    assert answer.answer is Read.COULDNT_CHECK
    assert "404" in answer.reason
    assert DISTINCTIVE not in answer.reason


def test_a_tree_github_doesnt_show_is_couldnt_check(reader, github, made):
    github.on(f"{made.REPO}/commits/{COMMIT}", made.commit_with_tree(COMMIT, TREE))
    answer = reader.file_modes(COMMIT, [DISTINCTIVE])
    assert answer.answer is Read.COULDNT_CHECK
    assert "404" in answer.reason


def test_no_answer_is_couldnt_check(reader, github):
    github.raises = OSError("connection reset")
    answer = reader.file_modes(COMMIT, [DISTINCTIVE])
    assert answer.answer is Read.COULDNT_CHECK
    assert DISTINCTIVE not in answer.reason


def test_a_server_error_is_couldnt_check(reader, github, made):
    github.on(f"{made.REPO}/commits/{COMMIT}", Reply(500, b"{}"))
    assert reader.file_modes(COMMIT, [DISTINCTIVE]).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize("commit", ["A" * 40, "a" * 39, None, f"{'a' * 40}/../x"])
def test_a_commit_of_the_wrong_shape_is_refused_and_sends_nothing(reader, github, commit):
    with pytest.raises(ValueError):
        reader.file_modes(commit, ["a.py"])
    assert github.sent == []


@pytest.mark.parametrize("paths", [[""], [None], "a.py", [7], None, 7])
def test_paths_that_arent_text_are_refused_and_send_nothing(reader, github, paths):
    with pytest.raises(ValueError) as refused:
        reader.file_modes(COMMIT, paths)
    assert github.sent == []
    assert DISTINCTIVE not in str(refused.value)


def test_a_refusal_never_repeats_a_path(reader):
    with pytest.raises(ValueError) as refused:
        reader.file_modes(COMMIT, [DISTINCTIVE, ""])
    assert DISTINCTIVE not in str(refused.value)
