"""Each read's answers, and where a reply proves absence."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.reader import CheckRun, GitHubReader, PullRequest, WorkflowRun

CHECKS = "/branches/main/protection/required_status_checks"


def test_a_check_run_gives_its_status_and_conclusion(reader, github, made):
    made.on_check_runs(github, made.COMMIT, made.check_runs(made.run(conclusion="failure")))
    answer = reader.check_run(made.COMMIT, "tests", page_limit=1)
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == CheckRun("tests", "completed", "failure", frozenset({made.APP_ID}))


def test_a_check_run_still_going_has_no_conclusion(reader, github, made):
    running = made.run(status="in_progress", conclusion=None)
    made.on_check_runs(github, made.COMMIT, made.check_runs(running))
    answer = reader.check_run(made.COMMIT, "tests", page_limit=1)
    assert answer.value == CheckRun("tests", "in_progress", None, frozenset({made.APP_ID}))


def test_check_runs_of_one_name_that_agree_give_the_one_answer(reader, github, made):
    runs = [made.run(number=1), made.run(number=2)]
    made.on_check_runs(github, made.COMMIT, made.check_runs(*runs))
    answer = reader.check_run(made.COMMIT, "tests", page_limit=1)
    assert answer.value == CheckRun("tests", "completed", "success", frozenset({made.APP_ID}))


def test_check_runs_of_one_name_that_agree_give_every_app_that_ran_them(reader, github, made):
    runs = [made.run(number=1), made.run(number=2, app=made.APP_ID + 1), made.run(number=3)]
    runs[2]["app"] = None
    made.on_check_runs(github, made.COMMIT, made.check_runs(*runs))
    answer = reader.check_run(made.COMMIT, "tests", page_limit=1)
    assert answer.value.apps == {made.APP_ID, made.APP_ID + 1, None}


def test_check_runs_of_one_name_that_disagree_are_couldnt_check(reader, github, made):
    runs = [made.run(number=1), made.run(number=2, conclusion="failure")]
    made.on_check_runs(github, made.COMMIT, made.check_runs(*runs))
    answer = reader.check_run(made.COMMIT, "tests", page_limit=1)
    assert answer.answer is Read.COULDNT_CHECK
    assert "disagree" in answer.reason


def test_the_check_runs_name_is_asked_for_as_given(reader, github, made):
    name = "build / tests (3.12) & more"
    made.on_check_runs(github, made.COMMIT, made.check_runs(made.run(name=name)), name=name)
    answer = reader.check_run(made.COMMIT, name, page_limit=1)
    assert answer.value == CheckRun(name, "completed", "success", frozenset({made.APP_ID}))


@pytest.mark.parametrize("name", ["", " tests", "tests\n", "a\x00b", 7, "x" * 256])
def test_a_check_name_of_the_wrong_shape_sends_nothing(reader, github, made, name):
    with pytest.raises(ValueError):
        reader.check_run(made.COMMIT, name, page_limit=1)
    assert github.sent == []


@pytest.mark.parametrize("limit", [0, -1, True, 1.5, "2"])
def test_a_page_limit_is_a_whole_number_from_one(reader, github, made, limit):
    with pytest.raises(ValueError, match="page limit"):
        reader.workflow_runs(made.COMMIT, page_limit=limit)
    with pytest.raises(ValueError, match="page limit"):
        reader.check_run(made.COMMIT, "tests", page_limit=limit)
    assert github.sent == []


def test_a_missing_commit_is_couldnt_check_never_not_there(reader, github, made):
    made.on_check_runs(github, made.COMMIT, made.check_runs())
    made.on_workflow_runs(github, made.COMMIT, made.workflow_runs())
    for answer in (
        reader.check_run(made.COMMIT, "tests", page_limit=1),
        reader.workflow_runs(made.COMMIT, page_limit=1),
    ):
        assert answer.answer is Read.COULDNT_CHECK
        assert "404" in answer.reason


def test_workflow_runs_are_given_in_githubs_order(reader, github, made):
    runs = [
        made.run(number=2, name="ci"),
        made.run(number=1, name="deploy", status="queued", conclusion=None),
    ]
    made.on_workflow_runs(github, made.COMMIT, made.workflow_runs(*runs))
    answer = reader.workflow_runs(made.COMMIT, page_limit=1)
    assert answer.value == (
        WorkflowRun(2, "ci", "completed", "success"),
        WorkflowRun(1, "deploy", "queued", None),
    )


def test_no_workflow_runs_at_a_commit_that_exists_is_not_there(reader, github, made):
    made.on_workflow_runs(github, made.COMMIT, made.workflow_runs())
    made.on_commit(github, made.COMMIT)
    answer = reader.workflow_runs(made.COMMIT, page_limit=1)
    assert answer.answer is Read.NOT_THERE
    assert answer.value is None


def test_a_list_that_fills_its_last_page_exactly_is_read_whole(reader, github, made):
    runs = [made.run(number=number) for number in range(1, 101)]
    made.on_workflow_runs(github, made.COMMIT, made.workflow_runs(*runs))
    answer = reader.workflow_runs(made.COMMIT, page_limit=1)
    assert answer.answer is Read.THE_ANSWER
    assert len(answer.value) == 100


def test_a_page_is_asked_for_by_number_and_github_links_are_never_followed(reader, github, made):
    first = [made.run(number=number) for number in range(1, 101)]
    made.on_workflow_runs(
        github,
        made.COMMIT,
        made.workflow_runs(*first, total=101),
        made.workflow_runs(made.run(number=101), total=101),
    )
    reader.workflow_runs(made.COMMIT, page_limit=3)
    assert [sent.query["page"] for sent in github.sent] == ["1", "2"]
    assert all(sent.query["per_page"] == "100" for sent in github.sent)


@pytest.mark.parametrize(
    ("status", "merge_base", "is_ancestor"),
    [
        ("ahead", "a" * 40, True),
        ("identical", "a" * 40, True),
        ("behind", "b" * 40, False),
        ("diverged", "c" * 40, False),
    ],
)
def test_a_comparison_says_whether_one_commit_is_an_ancestor(
    reader, github, made, status, merge_base, is_ancestor
):
    github.on(
        f"{made.REPO}/compare/{made.COMMIT}...{made.OTHER_COMMIT}",
        made.comparison(status, merge_base),
    )
    answer = reader.is_ancestor(made.COMMIT, made.OTHER_COMMIT)
    assert answer.answer is Read.THE_ANSWER
    assert answer.value is is_ancestor


def test_an_open_pull_request_has_no_merge_commit(reader, github, made):
    github.on(f"{made.REPO}/pulls/7", made.pull_request())
    answer = reader.pull_request(7)
    assert answer.value == PullRequest(7, "open", False, made.COMMIT, None)


def test_a_merged_pull_request_gives_its_merge_commit(reader, github, made):
    body = made.pull_request(state="closed", merged=True, merge_commit=made.THIRD_COMMIT)
    github.on(f"{made.REPO}/pulls/7", body)
    answer = reader.pull_request(7)
    assert answer.value == PullRequest(7, "closed", True, made.COMMIT, made.THIRD_COMMIT)


def test_a_pull_request_closed_without_a_merge(reader, github, made):
    github.on(f"{made.REPO}/pulls/7", made.pull_request(state="closed", merge_commit=None))
    answer = reader.pull_request(7)
    assert answer.value == PullRequest(7, "closed", False, made.COMMIT, None)


@pytest.mark.parametrize("number", [0, -3, True, "7", 7.0])
def test_a_pull_request_number_of_the_wrong_shape_sends_nothing(reader, github, number):
    with pytest.raises(ValueError):
        reader.pull_request(number)
    assert github.sent == []


def test_required_checks_are_given_sorted(reader, github, made):
    github.on(f"{made.REPO}{CHECKS}", made.protection("tests", "lint"))
    answer = reader.required_checks("main")
    assert answer.value == (
        RequiredCheck("lint", made.APP_ID),
        RequiredCheck("tests", made.APP_ID),
    )


def test_no_required_checks_only_when_githubs_reply_says_so(reader, github, made):
    github.on(f"{made.REPO}{CHECKS}", made.protection())
    answer = reader.required_checks("main")
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == ()


def test_a_branch_with_a_slash_is_one_path_segment(reader, github, made):
    path = f"{made.REPO}/branches/release%2F2026/protection/required_status_checks"
    github.on(path, made.protection("tests"))
    answer = reader.required_checks("release/2026")
    assert answer.value == (RequiredCheck("tests", made.APP_ID),)
    assert github.sent[0].url.split("?")[0].endswith(path)


def test_a_403_says_so_and_names_no_github_text(reader, github, made):
    github.on(f"{made.REPO}{CHECKS}", Reply(403, b'{"message": "Upgrade to GitHub Pro"}'))
    answer = reader.required_checks("main")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == "GitHub answered 403"


def test_every_request_takes_the_readers_timeout(reader, github, made):
    reader.pull_request(7)
    assert [sent.timeout for sent in github.sent] == [made.TIMEOUT]


@pytest.mark.parametrize("timeout", [0, None, True, float("nan")])
def test_a_reader_takes_a_positive_timeout(repository, token, outbound, timeout):
    with pytest.raises(ValueError, match="timeout"):
        GitHubReader(repository, token, outbound, timeout=timeout)


def test_a_reader_takes_its_token_as_a_secrets_value(repository, outbound, made):
    with pytest.raises(ValueError, match="secret's value"):
        GitHubReader(repository, made.TOKEN, outbound, timeout=made.TIMEOUT)


def test_an_answer_is_never_read_as_true_or_false():
    with pytest.raises(TypeError):
        bool(Read.THE_ANSWER)
    with pytest.raises(TypeError):
        bool(GitHubAnswer("a read", Read.NOT_THERE))


@pytest.mark.parametrize(
    ("answer", "value", "reason"),
    [
        (Read.THE_ANSWER, None, ""),
        (Read.NOT_THERE, (), ""),
        (Read.COULDNT_CHECK, None, ""),
        (Read.COULDNT_CHECK, None, "   "),
        (Read.THE_ANSWER, True, "why"),
        (Read.NOT_THERE, None, "why"),
        ("the answer", True, ""),
    ],
)
def test_an_answer_keeps_its_three_cases_apart(answer, value, reason):
    with pytest.raises(ValueError):
        GitHubAnswer("a read", answer, value, reason)
