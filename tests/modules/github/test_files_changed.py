"""The files a candidate commit changed from its base commit, read from GitHub's comparison."""

from urllib.parse import parse_qsl, urlsplit

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import Read
from sds.modules.github.reader import FILE_LIMIT
from sds.modules.github.repository import API_HOST

BASE = "a" * 40
CANDIDATE = "b" * 40
# A path no reason would hold by chance, so finding it in one shows a path leaked.
DISTINCTIVE = "src/zz-distinctive-made-up-path.py"
COMPARISON = f"compare/{BASE}...{CANDIDATE}"
# The comparison's first page, with one commit on it: what the read asks GitHub for.
FIRST_PAGE = {"page": 1, "per_page": 1}
ONE_COMMIT = [{"sha": CANDIDATE}]


@pytest.fixture
def compare(github, made):
    """Answers the comparison of BASE...CANDIDATE with `files`, the candidate ahead of its base."""

    def answer(files, status="ahead", merge_base=BASE, commits=ONE_COMMIT):
        github.on(
            f"{made.REPO}/{COMPARISON}",
            made.comparison(status, merge_base, files, commits),
            **FIRST_PAGE,
        )

    return answer


@pytest.mark.parametrize(
    "status", ["added", "removed", "modified", "changed", "copied", "unchanged"]
)
def test_each_status_but_a_rename_gives_its_filename(reader, compare, made, status):
    compare([made.file("docs/one.md", status, previous_filename="docs/source.md")])
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == frozenset({"docs/one.md"})


def test_a_rename_gives_its_old_and_new_path(reader, compare, made):
    compare([made.file("docs/new.md", "renamed", previous_filename="docs/old.md")])
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == frozenset({"docs/new.md", "docs/old.md"})
    assert answer.asked == f"the files {CANDIDATE} changed from {BASE}"


def test_every_listed_file_is_given(reader, compare, made):
    compare(
        [
            made.file("a.py", "added"),
            made.file("b.py", "removed"),
            made.file("c.py", "renamed", previous_filename="d.py"),
        ]
    )
    assert reader.files_changed(BASE, CANDIDATE).value == frozenset(
        {"a.py", "b.py", "c.py", "d.py"}
    )


def test_a_candidate_identical_to_its_base_changed_no_files(reader, compare):
    compare([], status="identical")
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == frozenset()


def test_a_list_one_short_of_githubs_limit_is_given_whole(reader, compare, made):
    compare([made.file(f"f{number}.py") for number in range(FILE_LIMIT - 1)])
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.THE_ANSWER
    assert len(answer.value) == FILE_LIMIT - 1


def test_githubs_documented_limit_is_300_files():
    assert FILE_LIMIT == 300


@pytest.mark.parametrize(
    ("status", "merge_base", "reason"),
    [
        ("behind", CANDIDATE, "the candidate isn't built on its base"),
        ("diverged", "c" * 40, "the candidate isn't built on its base"),
        ("ahead", "c" * 40, "GitHub's comparison says ahead with another merge base"),
        ("identical", "c" * 40, "GitHub's comparison says identical with another merge base"),
    ],
)
def test_a_candidate_not_built_on_its_base_is_couldnt_check(
    reader, compare, made, status, merge_base, reason
):
    compare([made.file(DISTINCTIVE)], status=status, merge_base=merge_base)
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert answer.reason == reason


@pytest.mark.parametrize(
    "files",
    [
        pytest.param([{"filename": DISTINCTIVE, "status": "moved"}], id="an unknown status"),
        pytest.param([{"filename": DISTINCTIVE}], id="no status"),
        pytest.param([{"status": "modified"}], id="no filename"),
        pytest.param([{"filename": 7, "status": "modified"}], id="a filename that isn't text"),
        pytest.param([{"filename": "", "status": "modified"}], id="an empty filename"),
        pytest.param([{"filename": DISTINCTIVE, "status": "renamed"}], id="a rename, no source"),
        pytest.param(
            [{"filename": DISTINCTIVE, "status": "renamed", "previous_filename": None}],
            id="a rename whose source isn't text",
        ),
        pytest.param([DISTINCTIVE], id="a file that isn't an object"),
        pytest.param(None, id="no list of files"),
    ],
)
def test_a_listed_file_of_the_wrong_shape_is_couldnt_check(reader, github, made, files):
    body = made.comparison("ahead", BASE, commits=ONE_COMMIT)
    if files is not None:
        body["files"] = files
    github.on(f"{made.REPO}/{COMPARISON}", body, **FIRST_PAGE)
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert DISTINCTIVE not in answer.reason


@pytest.mark.parametrize("extra", [0, 1])
def test_a_list_at_githubs_limit_may_leave_files_out_so_is_couldnt_check(
    reader, compare, made, extra
):
    compare([made.file(f"{DISTINCTIVE}{n}") for n in range(FILE_LIMIT + extra)])
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert "may leave files out" in answer.reason
    assert DISTINCTIVE not in answer.reason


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
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert said in answer.reason


def test_the_read_sends_one_get_for_the_comparisons_first_page_through_the_permit(
    reader, github, compare, made
):
    compare([made.file("a.py")])
    assert reader.files_changed(BASE, CANDIDATE).answer is Read.THE_ANSWER
    [sent] = github.sent
    assert sent.method == "GET"
    assert sent.body is None
    assert sent.path == f"{made.REPO}/{COMPARISON}"
    assert urlsplit(sent.url).netloc == API_HOST
    assert sorted(parse_qsl(urlsplit(sent.url).query)) == [("page", "1"), ("per_page", "1")]


@pytest.mark.parametrize(
    ("commits", "reason"),
    [
        pytest.param(
            [{"sha": BASE}, {"sha": CANDIDATE}],
            "GitHub's comparison didn't come back as its first page",
            id="two commits",
        ),
        pytest.param(None, "GitHub's reply has no commits", id="no commits"),
        pytest.param({"sha": CANDIDATE}, "GitHub's commits isn't a list", id="not a list"),
    ],
)
def test_a_reply_that_isnt_the_first_page_is_couldnt_check(reader, compare, made, commits, reason):
    compare([made.file(DISTINCTIVE)], commits=commits)
    answer = reader.files_changed(BASE, CANDIDATE)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None
    assert answer.reason == reason
    assert DISTINCTIVE not in answer.reason


def test_a_comparison_with_no_commits_is_a_first_page(reader, compare):
    compare([], status="identical", commits=[])
    assert reader.files_changed(BASE, CANDIDATE).value == frozenset()


def test_is_ancestor_reads_no_files_so_asks_for_no_page(reader, github, made):
    github.on(f"{made.REPO}/{COMPARISON}", made.comparison("ahead", BASE))
    assert reader.is_ancestor(BASE, CANDIDATE).value is True
    [sent] = github.sent
    assert sent.query == {}


@pytest.mark.parametrize("commit", ["a" * 39, "A" * 40, "main", "../" + "a" * 37])
def test_a_commit_of_the_wrong_shape_sends_nothing(reader, github, commit):
    with pytest.raises(ValueError):
        reader.files_changed(commit, CANDIDATE)
    with pytest.raises(ValueError):
        reader.files_changed(BASE, commit)
    assert github.sent == []
