"""A candidate commit's line-by-line changes from its base commit, read from GitHub's comparison."""

from urllib.parse import parse_qsl, urlsplit

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import Read
from sds.modules.github.reader import FILE_LIMIT, HUNK, FileChange
from sds.modules.github.repository import API_HOST

BASE = "a" * 40
CANDIDATE = "b" * 40
OTHER_BASE = "c" * 40
# A path and a patch line no reason would hold by chance, so finding one in a reason shows a leak.
DISTINCTIVE = "src/zz-distinctive-made-up-path.py"
DISTINCTIVE_LINE = "+zz_distinctive_made_up_line = 1"
COMPARISON = f"compare/{BASE}...{CANDIDATE}"
FIRST_PAGE = {"page": 1, "per_page": 1}
ONE_COMMIT = [{"sha": CANDIDATE}]
NO_PATCH = "GitHub's comparison leaves out a file's changes"
TWO_HUNKS = (
    "@@ -1,3 +1,3 @@ def first():\n"
    " kept = 1\n"
    "-gone = 2\n"
    "+come = 2\n"
    "@@ -40,2 +40,3 @@ class Second:\n"
    " also_kept = 3\n"
    "+added = 4"
)


def shaped(patch, status="modified"):
    """One listed file at the distinctive path, with `patch` as GitHub sends it."""
    return {"filename": DISTINCTIVE, "status": status, "patch": patch}


@pytest.fixture
def compare(github, made):
    """Answers `base`...CANDIDATE with `files`, the candidate ahead of its base."""

    def answer(files, status="ahead", merge_base=None, commits=ONE_COMMIT, base=BASE):
        github.on(
            f"{made.REPO}/compare/{base}...{CANDIDATE}",
            made.comparison(status, merge_base or base, files, commits),
            **FIRST_PAGE,
        )

    return answer


def test_a_modified_files_lines_are_given_in_order_each_hunk_header_as_one_marker(
    reader, compare, made
):
    compare([made.file("app.py", "modified", patch=TWO_HUNKS)])
    answer = reader.lines_changed(BASE, CANDIDATE)
    assert answer.answer is Read.THE_ANSWER
    assert answer.asked == f"the lines {CANDIDATE} changed from {BASE}"
    assert answer.value == (
        FileChange(
            "modified",
            "app.py",
            None,
            (
                HUNK,
                " kept = 1",
                "-gone = 2",
                "+come = 2",
                HUNK,
                " also_kept = 3",
                "+added = 4",
            ),
        ),
    )


def test_an_added_a_removed_and_a_renamed_file_each_give_their_lines(reader, compare, made):
    compare(
        [
            made.file("new.py", "added", patch="@@ -0,0 +1 @@\n+fresh = 1"),
            made.file("old.py", "removed", patch="@@ -1 +0,0 @@\n-stale = 1"),
            made.file(
                "moved.py",
                "renamed",
                previous_filename="was.py",
                patch="@@ -1 +1 @@\n-name = 1\n+name = 2",
            ),
        ]
    )
    assert reader.lines_changed(BASE, CANDIDATE).value == (
        FileChange("renamed", "moved.py", "was.py", (HUNK, "-name = 1", "+name = 2")),
        FileChange("added", "new.py", None, (HUNK, "+fresh = 1")),
        FileChange("removed", "old.py", None, (HUNK, "-stale = 1")),
    )


def test_a_no_newline_at_end_of_file_line_is_kept_whole(reader, compare, made):
    patch = "@@ -1 +1 @@\n-last = 1\n\\ No newline at end of file\n+last = 2"
    compare([made.file("end.py", patch=patch)])
    [change] = reader.lines_changed(BASE, CANDIDATE).value
    assert change.lines == (HUNK, "-last = 1", "\\ No newline at end of file", "+last = 2")


def test_a_candidate_identical_to_its_base_gives_no_files(reader, compare):
    compare([], status="identical")
    answer = reader.lines_changed(BASE, CANDIDATE)
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == ()


def test_files_are_given_sorted_by_path_whatever_githubs_order(reader, compare, made):
    patch = "@@ -1 +1 @@\n+x"
    compare([made.file(name, patch=patch) for name in ("c.py", "a.py", "b/z.py", "b.py")])
    paths = [change.path for change in reader.lines_changed(BASE, CANDIDATE).value]
    assert paths == ["a.py", "b.py", "b/z.py", "c.py"]


def test_two_bases_whose_patches_differ_only_in_hunk_numbers_give_equal_answers(
    reader, compare, made
):
    moved = TWO_HUNKS.replace("-1,3 +1,3", "-9,3 +9,3").replace("-40,2 +40,3", "-77,2 +78,3")
    compare([made.file("app.py", patch=TWO_HUNKS)])
    compare([made.file("app.py", patch=moved)], base=OTHER_BASE)
    first = reader.lines_changed(BASE, CANDIDATE)
    second = reader.lines_changed(OTHER_BASE, CANDIDATE)
    assert first.answer is Read.THE_ANSWER
    assert first.value == second.value


def test_a_list_one_short_of_githubs_limit_is_given_whole(reader, compare, made):
    compare([made.file(f"f{n}.py", patch="@@ -1 +1 @@\n+x") for n in range(FILE_LIMIT - 1)])
    assert len(reader.lines_changed(BASE, CANDIDATE).value) == FILE_LIMIT - 1


@pytest.mark.parametrize(
    "listed",
    [
        pytest.param({"status": "modified", "binary": True}, id="a binary file"),
        pytest.param(
            {"status": "modified", "additions": 3, "deletions": 2, "changes": 5},
            id="a modified file with counts",
        ),
    ],
)
def test_a_file_without_a_patch_is_couldnt_check(reader, compare, made, listed):
    compare([made.file(DISTINCTIVE, **listed)])
    answer = reader.lines_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert answer.reason == NO_PATCH


@pytest.mark.parametrize(
    ("listed", "reason"),
    [
        pytest.param(
            shaped(None),
            "GitHub's patch isn't text",
            id="a patch that isn't text",
        ),
        pytest.param(
            shaped(""),
            "GitHub's patch isn't text",
            id="an empty patch",
        ),
        pytest.param(
            shaped(f"@@ -1 +1 @@\n*{DISTINCTIVE}"),
            "a line of GitHub's patch starts with a character it doesn't document",
            id="a line with an unknown first character",
        ),
        pytest.param(
            shaped(f"@@ -1 +1 @@\n{DISTINCTIVE_LINE}\n"),
            "a line of GitHub's patch starts with a character it doesn't document",
            id="an empty last line",
        ),
        pytest.param(
            shaped(DISTINCTIVE_LINE),
            "GitHub's patch doesn't start with a hunk header",
            id="no hunk header first",
        ),
        pytest.param(
            shaped(f"@@ {DISTINCTIVE} @@\n+x"),
            "a hunk header in GitHub's patch isn't in its documented form",
            id="a hunk header of the wrong form",
        ),
        pytest.param(
            shaped("@@ -1 +1 @@\n+x", "moved"),
            "GitHub's status isn't one it documents",
            id="an unknown status",
        ),
        pytest.param(
            shaped("@@ -1 +1 @@\n+x", "renamed"),
            "GitHub's reply has no previous_filename",
            id="a rename without its old path",
        ),
    ],
)
def test_a_file_of_the_wrong_shape_is_couldnt_check(reader, compare, listed, reason):
    compare([listed])
    answer = reader.lines_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert answer.reason == reason


@pytest.mark.parametrize(
    ("status", "merge_base", "commits", "reason"),
    [
        ("behind", CANDIDATE, ONE_COMMIT, "the candidate isn't built on its base"),
        ("diverged", "c" * 40, ONE_COMMIT, "the candidate isn't built on its base"),
        (
            "ahead",
            BASE,
            [{"sha": BASE}, {"sha": CANDIDATE}],
            "GitHub's comparison didn't come back as its first page",
        ),
    ],
    ids=["behind", "diverged", "a second page"],
)
def test_a_comparison_the_shared_helper_refuses_is_couldnt_check(
    reader, compare, made, status, merge_base, commits, reason
):
    compare(
        [made.file(DISTINCTIVE, patch=f"@@ -1 +1 @@\n{DISTINCTIVE_LINE}")],
        status=status,
        merge_base=merge_base,
        commits=commits,
    )
    answer = reader.lines_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == reason


def test_a_list_at_githubs_limit_may_leave_files_out_so_is_couldnt_check(reader, compare, made):
    patch = f"@@ -1 +1 @@\n{DISTINCTIVE_LINE}"
    compare([made.file(f"{DISTINCTIVE}{n}", patch=patch) for n in range(FILE_LIMIT)])
    answer = reader.lines_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == f"GitHub's comparison lists {FILE_LIMIT} files, and may leave files out"


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (Reply(404, b'{"message": "Not Found"}'), "404"),
        (Reply(502, b"{}"), "502"),
        (Reply(200, b"<html>"), "isn't a JSON object"),
    ],
)
def test_a_reply_that_cant_be_read_is_couldnt_check(reader, github, made, reply, said):
    github.on(f"{made.REPO}/{COMPARISON}", reply, **FIRST_PAGE)
    answer = reader.lines_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert said in answer.reason


@pytest.mark.parametrize(
    "listed",
    [
        {"status": "modified"},
        {"status": "modified", "patch": 7},
        {"status": "modified", "patch": f"@@ -1 +1 @@\n?{DISTINCTIVE_LINE}"},
        {"status": "modified", "patch": DISTINCTIVE_LINE},
        {"status": "modified", "patch": f"@@ {DISTINCTIVE_LINE} @@"},
        {"status": "moved", "patch": f"@@ -1 +1 @@\n{DISTINCTIVE_LINE}"},
        {"status": "renamed", "patch": f"@@ -1 +1 @@\n{DISTINCTIVE_LINE}"},
    ],
)
def test_no_path_and_no_patch_line_appears_in_any_reason(reader, compare, made, listed):
    compare([made.file(DISTINCTIVE, **listed)])
    answer = reader.lines_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert DISTINCTIVE not in answer.reason
    assert DISTINCTIVE_LINE not in answer.reason
    assert "zz" not in answer.reason


def test_the_read_sends_one_get_for_the_comparisons_first_page_through_the_permit(
    reader, github, compare, made
):
    compare([made.file("a.py", patch="@@ -1 +1 @@\n+x")])
    assert reader.lines_changed(BASE, CANDIDATE).answer is Read.THE_ANSWER
    [sent] = github.sent
    assert sent.method == "GET"
    assert sent.body is None
    assert sent.path == f"{made.REPO}/{COMPARISON}"
    assert urlsplit(sent.url).netloc == API_HOST
    assert sorted(parse_qsl(urlsplit(sent.url).query)) == [("page", "1"), ("per_page", "1")]


@pytest.mark.parametrize("commit", ["a" * 39, "A" * 40, "main", "../" + "a" * 37])
def test_a_commit_of_the_wrong_shape_sends_nothing(reader, github, commit):
    with pytest.raises(ValueError):
        reader.lines_changed(commit, CANDIDATE)
    with pytest.raises(ValueError):
        reader.lines_changed(BASE, commit)
    assert github.sent == []
