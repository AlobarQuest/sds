"""Rule 30, the GitHub reader's part: what GitHub returns is checked before it's used.

A reply that doesn't prove the answer gives couldn't check, never a default: a 404, a body of the
wrong shape, an unknown value, or a list that runs past its page limit.
"""

import json

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from sds.modules.github import files_changed_call, locked_version_call, member_checks_call
from sds.modules.github.answers import Read
from sds.modules.github.reader import ENTRIES_KEY

CHECKS = "/branches/main/protection/required_status_checks"


@pytest.mark.parametrize("status", [401, 403, 404, 422, 429, 500, 502, 503, 504])
def test_rule_30_a_failed_reply_is_couldnt_check_for_every_read(reader, github, made, status):
    github.on(f"{made.REPO}/pulls/7", Reply(status, b"{}"))
    github.on(f"{made.REPO}/compare/{made.COMMIT}...{made.OTHER_COMMIT}", Reply(status, b"{}"))
    github.on(f"{made.REPO}{CHECKS}", Reply(status, b"{}"))
    made.on_check_runs(github, made.COMMIT, Reply(status, b"{}"))
    made.on_workflow_runs(github, made.COMMIT, Reply(status, b"{}"))
    made.on_lock(github, made.COMMIT, Reply(status, b"{}"))
    github.on(made.REPO, Reply(status, b"{}"))
    answers = [
        reader.check_run(made.COMMIT, "tests", page_limit=2),
        reader.is_ancestor(made.COMMIT, made.OTHER_COMMIT),
        reader.pull_request(7),
        reader.workflow_runs(made.COMMIT, page_limit=2),
        reader.required_checks("main"),
        reader.locked_version(made.COMMIT, "left-pad"),
        reader.default_branch_head(),
    ]
    for answer in answers:
        assert answer.answer is Read.COULDNT_CHECK
        assert str(status) in answer.reason


def test_rule_30_an_unprotected_branch_is_couldnt_check_never_no_required_checks(
    reader, github, made
):
    github.on(f"{made.REPO}{CHECKS}", Reply(404, b'{"message": "Branch not protected"}'))
    answer = reader.required_checks("main")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None


def test_rule_30_an_empty_list_of_check_runs_is_not_there_only_at_a_commit_that_exists(
    reader, github, made
):
    made.on_check_runs(github, made.COMMIT, made.check_runs())
    assert reader.check_run(made.COMMIT, "tests", page_limit=2).answer is Read.COULDNT_CHECK
    made.on_commit(github, made.COMMIT)
    assert reader.check_run(made.COMMIT, "tests", page_limit=2).answer is Read.NOT_THERE


def test_rule_30_a_commit_reply_for_another_commit_proves_nothing(reader, github, made):
    made.on_check_runs(github, made.COMMIT, made.check_runs())
    github.on(f"{made.REPO}/commits/{made.COMMIT}", {"sha": made.OTHER_COMMIT})
    assert reader.check_run(made.COMMIT, "tests", page_limit=2).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize(
    "body",
    [b"not json", b"", b"[1, 2]", b"null", b'{"total_count": NaN, "check_runs": []}', b"\xff"],
)
def test_rule_30_a_body_that_isnt_a_json_object_is_couldnt_check(reader, github, made, body):
    made.on_check_runs(github, made.COMMIT, Reply(200, body))
    github.on(f"{made.REPO}/pulls/7", Reply(200, body))
    assert reader.check_run(made.COMMIT, "tests", page_limit=2).answer is Read.COULDNT_CHECK
    assert reader.pull_request(7).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize(
    "change",
    [
        {"head_sha": "A" * 40},
        {"head_sha": "a" * 39},
        {"head_sha": "b" * 40},
        {"head_sha": None},
        {"status": "finished"},
        {"status": None},
        {"status": []},
        {"status": {}},
        {"conclusion": ["success"]},
        {"conclusion": "passed"},
        {"conclusion": "startup_failure"},
        {"conclusion": None},
        {"status": "in_progress", "conclusion": "success"},
        {"id": "1"},
        {"id": True},
        {"id": 1.0},
        {"id": -1},
        {"name": "other"},
    ],
)
def test_rule_30_a_check_run_of_the_wrong_shape_is_couldnt_check(reader, github, made, change):
    made.on_check_runs(github, made.COMMIT, made.check_runs({**made.run(), **change}))
    assert reader.check_run(made.COMMIT, "tests", page_limit=2).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize(
    "change",
    [{"head_sha": made_commit} for made_commit in ("A" * 40, "b" * 40, 7)]
    + [{"status": "done"}, {"conclusion": "unknown"}, {"id": "9"}, {"id": False}, {"name": 3}],
)
def test_rule_30_a_workflow_run_of_the_wrong_shape_is_couldnt_check(reader, github, made, change):
    made.on_workflow_runs(github, made.COMMIT, made.workflow_runs({**made.run(), **change}))
    assert reader.workflow_runs(made.COMMIT, page_limit=2).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize("total", [-1, "1", True, None, 1.0])
def test_rule_30_a_total_count_that_isnt_a_whole_number_is_couldnt_check(
    reader, github, made, total
):
    body = {"total_count": total, "workflow_runs": [made.run()]}
    made.on_workflow_runs(github, made.COMMIT, body)
    assert reader.workflow_runs(made.COMMIT, page_limit=2).answer is Read.COULDNT_CHECK


def test_rule_30_a_list_past_the_page_limit_is_couldnt_check_never_part_given_as_whole(
    reader, github, made
):
    full = [made.run(number=number) for number in range(1, 101)]
    more = [made.run(number=number) for number in range(101, 151)]
    made.on_workflow_runs(
        github,
        made.COMMIT,
        made.workflow_runs(*full, total=150),
        made.workflow_runs(*more, total=150),
    )
    assert reader.workflow_runs(made.COMMIT, page_limit=1).answer is Read.COULDNT_CHECK
    whole = reader.workflow_runs(made.COMMIT, page_limit=2)
    assert whole.answer is Read.THE_ANSWER
    assert len(whole.value) == 150


def test_rule_30_a_list_shorter_than_its_total_is_couldnt_check(reader, github, made):
    made.on_workflow_runs(github, made.COMMIT, made.workflow_runs(made.run(), total=2))
    assert reader.workflow_runs(made.COMMIT, page_limit=5).answer is Read.COULDNT_CHECK


def test_rule_30_a_list_that_shifts_between_pages_is_couldnt_check(reader, github, made):
    first = [made.run(number=number) for number in range(1, 101)]
    shifted = [made.run(number=100), made.run(number=101)]
    made.on_workflow_runs(
        github,
        made.COMMIT,
        made.workflow_runs(*first, total=102),
        made.workflow_runs(*shifted, total=102),
    )
    assert reader.workflow_runs(made.COMMIT, page_limit=5).answer is Read.COULDNT_CHECK


def test_rule_30_a_total_count_that_changes_between_pages_is_couldnt_check(reader, github, made):
    first = [made.run(number=number) for number in range(1, 101)]
    made.on_workflow_runs(
        github,
        made.COMMIT,
        made.workflow_runs(*first, total=102),
        made.workflow_runs(made.run(number=101), total=101),
    )
    assert reader.workflow_runs(made.COMMIT, page_limit=5).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize(
    "change",
    [
        {"merged": None},
        {"merged": "false"},
        {"state": "draft"},
        {"state": ["open"]},
        {"number": 8},
        {"number": "7"},
        {"head": {"sha": "x" * 40}},
        {"head": None},
        {"state": "open", "merged": True},
        {"state": "closed", "merged": True, "merge_commit_sha": None},
        {"state": "closed", "merged": True, "merge_commit_sha": "c" * 39},
    ],
)
def test_rule_30_a_pull_request_of_the_wrong_shape_is_couldnt_check(reader, github, made, change):
    github.on(f"{made.REPO}/pulls/7", {**made.pull_request(), **change})
    assert reader.pull_request(7).answer is Read.COULDNT_CHECK


def test_rule_30_a_pull_request_without_its_merged_field_is_couldnt_check(reader, github, made):
    body = made.pull_request()
    del body["merged"]
    github.on(f"{made.REPO}/pulls/7", body)
    assert reader.pull_request(7).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize(
    "body",
    [
        {"status": "unknown", "merge_base_commit": {"sha": "a" * 40}},
        {"status": {"ahead": 1}, "merge_base_commit": {"sha": "a" * 40}},
        {"status": "ahead", "merge_base_commit": {"sha": "c" * 40}},
        {"status": "behind", "merge_base_commit": {"sha": "a" * 40}},
        {"status": "identical", "merge_base_commit": {"sha": "b" * 40}},
        {"status": "diverged", "merge_base_commit": {"sha": "a" * 40}},
        {"status": "ahead"},
        {"status": "ahead", "merge_base_commit": {"sha": "A" * 40}},
    ],
)
def test_rule_30_a_comparison_that_doesnt_agree_with_itself_is_couldnt_check(
    reader, github, made, body
):
    github.on(f"{made.REPO}/compare/{made.COMMIT}...{made.OTHER_COMMIT}", body)
    assert reader.is_ancestor(made.COMMIT, made.OTHER_COMMIT).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize(
    "body",
    [
        {"contexts": None, "checks": []},
        {"contexts": ["tests", 3], "checks": [{"context": "tests"}]},
        {"contexts": ["tests"]},
        {"contexts": ["tests"], "checks": [{"context": "lint", "app_id": None}]},
        {"contexts": [""], "checks": [{"context": "", "app_id": None}]},
        {"checks": [{"context": "tests", "app_id": None}]},
    ],
)
def test_rule_30_required_checks_of_the_wrong_shape_are_couldnt_check(reader, github, made, body):
    github.on(f"{made.REPO}{CHECKS}", body)
    assert reader.required_checks("main").answer is Read.COULDNT_CHECK


@pytest.mark.parametrize("name", [" tests", "tests ", "tests\n", "te\tsts", "tests\x00"])
def test_rule_30_a_required_check_name_of_the_wrong_shape_is_couldnt_check_never_an_error(
    reader, github, made, name
):
    github.on(f"{made.REPO}{CHECKS}", made.protection(name))
    assert reader.required_checks("main").answer is Read.COULDNT_CHECK
    github.on(made.REPO, made.repository("main"))
    assert member_checks_call.read(reader, made.COMMIT).answer is Answer.COULDNT_CHECK
    assert [sent.path for sent in github.sent if "check-runs" in sent.path] == []


@pytest.mark.parametrize("app_id", ["15368", 0, -2, 1.5, True, {"id": 15368}])
def test_rule_30_a_required_checks_app_of_the_wrong_shape_is_couldnt_check(
    reader, github, made, app_id
):
    github.on(f"{made.REPO}{CHECKS}", made.protection("tests", app_id=app_id))
    assert reader.required_checks("main").answer is Read.COULDNT_CHECK


def test_rule_30_one_required_check_named_with_two_apps_is_couldnt_check(reader, github, made):
    body = made.protection("tests")
    body["checks"].append({"context": "tests", "app_id": made.APP_ID + 1})
    github.on(f"{made.REPO}{CHECKS}", body)
    assert reader.required_checks("main").answer is Read.COULDNT_CHECK


@pytest.mark.parametrize("app", [{}, {"id": "1"}, {"id": -1}, "an-app", 7])
def test_rule_30_a_check_runs_app_of_the_wrong_shape_is_couldnt_check(reader, github, made, app):
    run = made.run() | {"app": app}
    made.on_check_runs(github, made.COMMIT, made.check_runs(run))
    assert reader.check_run(made.COMMIT, "tests", page_limit=2).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize(
    "lock",
    [
        {"lockfileVersion": 1, ENTRIES_KEY: {"node_modules/left-pad": {"version": "1.3.0"}}},
        {"lockfileVersion": 3, ENTRIES_KEY: {"node_modules/left-pad": {"version": ""}}},
        {"lockfileVersion": 3, ENTRIES_KEY: {"node_modules/left-pad": "1.3.0"}},
        {"lockfileVersion": 3, ENTRIES_KEY: []},
        {"lockfileVersion": 3},
    ],
)
def test_rule_30_a_lock_file_of_the_wrong_shape_is_couldnt_check_never_a_version(
    reader, github, made, lock
):
    made.on_lock(github, made.COMMIT, made.contents(lock))
    answer = reader.locked_version(made.COMMIT, "left-pad")
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.value is None


def test_rule_30_a_lock_file_github_doesnt_send_whole_is_couldnt_check(reader, github, made):
    lock = made.lock({"node_modules/left-pad": {"version": "1.3.0"}})
    larger = made.contents(lock, encoding="none", content="")
    made.on_lock(github, made.COMMIT, larger)
    assert reader.locked_version(made.COMMIT, "left-pad").answer is Read.COULDNT_CHECK


def test_rule_30_a_locked_version_reply_for_another_dependency_is_couldnt_check(made):
    read = locked_version_call.read_reply
    side = {"answer": "the answer", "version": "1.3.0"}
    text = json.dumps(
        {
            "name": "right-pad",
            "base": made.COMMIT,
            "commit": made.OTHER_COMMIT,
            "at_base": side,
            "at_commit": side,
        }
    )
    for answer in read(text, "left-pad", made.COMMIT, made.OTHER_COMMIT):
        assert answer.answer is Read.COULDNT_CHECK
        assert answer.value is None


@pytest.mark.parametrize(
    "body",
    [
        b'{"number": 7, "number": 7}',
        b'{"number": ' + b"[" * 100_000 + b"]" * 100_000 + b"}",
        b'{"number": NaN}',
    ],
)
def test_rule_30_a_body_naming_a_key_twice_nesting_too_deep_or_holding_nan_isnt_an_object(
    reader, github, made, body
):
    github.on(f"{made.REPO}/pulls/7", Reply(200, body))
    answer = reader.pull_request(7)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.reason == "GitHub's reply isn't a JSON object"


@pytest.mark.parametrize("changed", [{"type": "symlink"}, {"path": "Dockerfile.dev"}, {"type": 1}])
def test_rule_30_a_file_read_whose_reply_isnt_that_file_is_couldnt_check(
    reader, github, made, changed
):
    whole = {"size": 4, "encoding": "base64", "content": "RlJPTQ=="}
    found = {"type": "file", "path": "Dockerfile", "sha": "d" * 40} | whole
    github.on(f"{made.REPO}/contents/Dockerfile", found, ref=made.COMMIT)
    assert reader.text_at(made.COMMIT, "Dockerfile").value == "FROM"
    found |= changed
    github.on(f"{made.REPO}/contents/Dockerfile", found, ref=made.COMMIT)
    assert reader.text_at(made.COMMIT, "Dockerfile").answer is Read.COULDNT_CHECK


def test_rule_30_a_protection_whose_checks_disagree_is_couldnt_check(reader, github, made):
    checks = made.protection("tests") | {"contexts": ["tests", "lint"]}
    github.on(f"{made.REPO}/branches/main", {"name": "main", "protected": True})
    github.on(f"{made.REPO}/branches/main/protection", {"required_status_checks": checks})
    assert reader.protection("main").answer is Read.COULDNT_CHECK


@pytest.mark.parametrize("status", [True, 99, 600, "403", 4.03, None])
def test_rule_30_a_replys_status_that_isnt_an_http_status_is_couldnt_check_and_never_shown(
    made, status
):
    checks = {"checks_at": made.COMMIT, "answer": Answer.COULDNT_CHECK.value, "status": status}
    files = {
        "base": made.COMMIT,
        "commit": made.OTHER_COMMIT,
        "answer": Read.COULDNT_CHECK.value,
        "status": status,
    }
    checks_read = member_checks_call.read_reply(json.dumps(checks), made.COMMIT)
    files_read = files_changed_call.read_reply(json.dumps(files), made.COMMIT, made.OTHER_COMMIT)
    assert checks_read.reason != member_checks_call.COULDNT_READ
    assert checks_read.status is None
    assert files_read.reason != files_changed_call.COULDNT_READ
    assert files_read.status is None
