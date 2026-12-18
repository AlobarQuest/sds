"""The member's checks read and its call: the default branch's required checks, each one's runs at
the candidate's exact commit, three answers, and a strict read of the reply."""

import json

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.member_checks_call import (
    COULDNT_READ,
    NO_CHECKS,
    NOT_DONE,
    NOT_READ,
    NOT_RUN,
    MemberChecks,
    ask,
    asked,
    read,
    read_reply,
    reply,
)
from tests.modules.github.conftest import Made

BRANCH = "trunk"
OTHER = "e" * 40


def on_rule(github, made, *contexts, branch=BRANCH, app_id=Made.APP_ID):
    """The repository's default branch is `branch`, whose protection requires `contexts`, each
    from the app `app_id`."""
    github.on(made.REPO, made.repository(branch))
    github.on(
        f"{made.REPO}/branches/{branch}/protection/required_status_checks",
        made.protection(*contexts, app_id=app_id),
    )


def on_run(github, made, name, status="completed", conclusion: str | None = "success", app=None):
    run = made.run(name=name, status=status, conclusion=conclusion, app=app)
    made.on_check_runs(github, made.COMMIT, made.check_runs(run), name=name)


def test_every_required_check_that_completed_with_success_is_passed(reader, github, made):
    on_rule(github, made, "tests", "lint")
    on_run(github, made, "tests")
    on_run(github, made, "lint")
    assert read(reader, made.COMMIT) == MemberChecks(Answer.PASSED, ("lint", "tests"))


def test_the_required_checks_come_from_the_default_branchs_rule(reader, github, made):
    on_rule(github, made, "tests")
    on_run(github, made, "tests")
    read(reader, made.COMMIT)
    paths = [sent.path for sent in github.sent]
    assert paths[:2] == [
        made.REPO,
        f"{made.REPO}/branches/{BRANCH}/protection/required_status_checks",
    ]
    assert f"{made.REPO}/commits/{made.COMMIT}/check-runs" in paths


def test_a_check_that_completed_with_another_conclusion_is_failed_by_name(reader, github, made):
    on_rule(github, made, "tests", "lint")
    on_run(github, made, "tests", conclusion="failure")
    on_run(github, made, "lint")
    assert read(reader, made.COMMIT) == MemberChecks(Answer.FAILED, ("lint", "tests"), ("tests",))


def test_failed_outranks_a_check_still_running(reader, github, made):
    on_rule(github, made, "tests", "lint")
    on_run(github, made, "tests", status="in_progress", conclusion=None)
    on_run(github, made, "lint", conclusion="cancelled")
    assert read(reader, made.COMMIT).answer is Answer.FAILED


@pytest.mark.parametrize("conclusion", ["skipped", "neutral"])
def test_a_required_check_that_didnt_run_is_couldnt_check_never_passed_or_failed(
    reader, github, made, conclusion
):
    on_rule(github, made, "tests", "lint")
    on_run(github, made, "tests", conclusion=conclusion)
    on_run(github, made, "lint")
    checks = read(reader, made.COMMIT)
    assert (checks.answer, checks.reason) == (Answer.COULDNT_CHECK, NOT_RUN)


@pytest.mark.parametrize("conclusion", ["skipped", "neutral"])
def test_failed_outranks_a_check_that_didnt_run(reader, github, made, conclusion):
    on_rule(github, made, "tests", "lint")
    on_run(github, made, "tests", conclusion=conclusion)
    on_run(github, made, "lint", conclusion="failure")
    assert read(reader, made.COMMIT) == MemberChecks(Answer.FAILED, ("lint", "tests"), ("lint",))


@pytest.mark.parametrize("conclusion", ["success", "skipped", "failure"])
def test_a_run_from_another_app_than_the_rule_names_is_failed(reader, github, made, conclusion):
    on_rule(github, made, "tests", "lint")
    on_run(github, made, "tests", conclusion=conclusion, app=made.APP_ID + 1)
    on_run(github, made, "lint")
    assert read(reader, made.COMMIT) == MemberChecks(Answer.FAILED, ("lint", "tests"), ("tests",))


def test_a_run_from_the_named_app_beside_one_from_another_is_failed(reader, github, made):
    on_rule(github, made, "tests")
    runs = made.check_runs(made.run(), made.run(number=2, app=made.APP_ID + 1))
    made.on_check_runs(github, made.COMMIT, runs, name="tests")
    assert read(reader, made.COMMIT) == MemberChecks(Answer.FAILED, ("tests",), ("tests",))


@pytest.mark.parametrize("app_id", [None, -1])
def test_a_rule_that_names_no_app_takes_a_run_from_any_app(reader, github, made, app_id):
    on_rule(github, made, "tests", app_id=app_id)
    on_run(github, made, "tests", app=made.APP_ID + 1)
    assert read(reader, made.COMMIT) == MemberChecks(Answer.PASSED, ("tests",))


def test_a_check_still_running_is_couldnt_check(reader, github, made):
    on_rule(github, made, "tests")
    on_run(github, made, "tests", status="queued", conclusion=None)
    checks = read(reader, made.COMMIT)
    assert (checks.answer, checks.reason) == (Answer.COULDNT_CHECK, NOT_DONE)


def test_a_check_with_no_run_at_the_commit_is_couldnt_check(reader, github, made):
    on_rule(github, made, "tests")
    made.on_check_runs(github, made.COMMIT, made.check_runs(), name="tests")
    made.on_commit(github, made.COMMIT)
    checks = read(reader, made.COMMIT)
    assert (checks.answer, checks.reason) == (Answer.COULDNT_CHECK, NOT_DONE)


def test_no_required_check_is_couldnt_check_never_passed(reader, github, made):
    on_rule(github, made)
    checks = read(reader, made.COMMIT)
    assert (checks.answer, checks.reason) == (Answer.COULDNT_CHECK, NO_CHECKS)
    assert [sent.path for sent in github.sent if "check-runs" in sent.path] == []


def test_a_branch_with_no_rule_is_couldnt_check(reader, github, made):
    github.on(made.REPO, made.repository(BRANCH))
    assert read(reader, made.COMMIT).answer is Answer.COULDNT_CHECK


def test_a_default_branch_that_cant_be_read_is_couldnt_check_and_reads_no_rule(
    reader, github, made
):
    github.on(made.REPO, {"full_name": "example-owner/example-app"})
    assert read(reader, made.COMMIT).answer is Answer.COULDNT_CHECK
    assert len(github.sent) == 1


def test_runs_that_cant_be_read_are_couldnt_check(reader, github, made):
    on_rule(github, made, "tests")
    made.on_check_runs(github, made.COMMIT, {"check_runs": "not a list"}, name="tests")
    assert read(reader, made.COMMIT).answer is Answer.COULDNT_CHECK


def test_a_default_branch_github_refuses_is_couldnt_check_with_githubs_status(reader, github, made):
    github.on(made.REPO, Reply(403, b'{"message": "Resource not accessible"}'))
    checks = read(reader, made.COMMIT)
    assert (checks.answer, checks.status) == (Answer.COULDNT_CHECK, 403)


def test_runs_github_refuses_are_couldnt_check_with_githubs_status(reader, github, made):
    on_rule(github, made, "tests")
    made.on_check_runs(github, made.COMMIT, Reply(502, b"{}"), name="tests")
    checks = read(reader, made.COMMIT)
    assert (checks.answer, checks.reason, checks.status) == (Answer.COULDNT_CHECK, NOT_READ, 502)


@pytest.mark.parametrize("refused_first", [True, False])
def test_githubs_status_isnt_hidden_by_another_check_read_without_one(
    reader, github, made, refused_first
):
    on_rule(github, made, "lint", "tests")
    refused, unreadable = ("lint", "tests") if refused_first else ("tests", "lint")
    made.on_check_runs(github, made.COMMIT, Reply(403, b"{}"), name=refused)
    made.on_check_runs(github, made.COMMIT, {"check_runs": "not a list"}, name=unreadable)
    checks = read(reader, made.COMMIT)
    assert (checks.reason, checks.status) == (NOT_READ, 403)


def test_the_ask_comes_back_as_its_commit():
    assert asked(ask(OTHER)) == OTHER


@pytest.mark.parametrize(
    "text", ["", "[]", "{}", '{"checks_at": "nope"}', '{"checks_at": "' + OTHER + '", "more": 1}']
)
def test_an_ask_of_another_shape_is_refused(text):
    with pytest.raises(ValueError):
        asked(text)


@pytest.mark.parametrize(
    "checks",
    [
        MemberChecks(Answer.PASSED, ("lint", "tests")),
        MemberChecks(Answer.FAILED, ("lint", "tests"), ("tests",)),
    ],
)
def test_passed_and_failed_come_back_as_they_were_sent(checks):
    assert read_reply(reply(OTHER, checks), OTHER) == checks


def test_couldnt_check_comes_back_with_the_fixed_reason_and_none_of_githubs_words():
    sent = reply(OTHER, MemberChecks(Answer.COULDNT_CHECK, reason="GitHub said something"))
    assert "GitHub said" not in sent
    assert read_reply(sent, OTHER) == MemberChecks(Answer.COULDNT_CHECK, reason=COULDNT_READ)


@pytest.mark.parametrize("why", [NO_CHECKS, NOT_DONE, NOT_READ, NOT_RUN])
def test_couldnt_check_comes_back_with_the_reads_own_fixed_reason(why):
    sent = reply(OTHER, MemberChecks(Answer.COULDNT_CHECK, reason=why))
    assert read_reply(sent, OTHER) == MemberChecks(Answer.COULDNT_CHECK, reason=why)


@pytest.mark.parametrize("why", [NOT_READ, "GitHub answered 403"])
def test_couldnt_check_comes_back_with_githubs_status(why):
    sent = reply(OTHER, MemberChecks(Answer.COULDNT_CHECK, reason=why, status=403))
    told = why if why == NOT_READ else COULDNT_READ
    assert read_reply(sent, OTHER) == MemberChecks(Answer.COULDNT_CHECK, reason=told, status=403)


@pytest.mark.parametrize("status", [True, 99, 600, "403"])
def test_a_status_that_isnt_an_http_status_is_refused(status):
    with pytest.raises(ValueError):
        MemberChecks(Answer.COULDNT_CHECK, reason=NOT_READ, status=status)


def test_only_couldnt_check_holds_a_status():
    with pytest.raises(ValueError):
        MemberChecks(Answer.PASSED, ("tests",), status=403)


def body(**changed):
    whole = {"checks_at": OTHER, "answer": "passed", "required": ["tests"], "failed": []}
    whole |= changed
    return json.dumps({key: value for key, value in whole.items() if value is not None})


UNREADABLE = {
    "not JSON": "the checks passed",
    "another commit": body(checks_at="f" * 40),
    "an unknown answer": body(answer="fine"),
    "an unknown key": body(more=1),
    "no required list": body(required=None),
    "failed with no failed check": body(answer="failed"),
    "passed with a failed check": body(failed=["tests"]),
    "a failed check that isn't required": body(answer="failed", failed=["lint"]),
    "passed with no check": body(required=[]),
    "a check named twice": body(required=["tests", "tests"]),
    "a check name that isn't one": body(required=[" tests"]),
    "couldn't check with checks": body(answer="couldn't check"),
    "a reason that isn't the read's": body(
        answer="couldn't check", required=None, failed=None, reason="GitHub said this"
    ),
    "a status with passed": body(status=403),
    "a status that isn't one": body(answer="couldn't check", required=None, failed=None, status=1),
}


@pytest.mark.parametrize("text", UNREADABLE.values(), ids=UNREADABLE.keys())
def test_a_reply_of_another_shape_is_couldnt_check_with_a_fixed_reason(text):
    checks = read_reply(text, OTHER)
    assert checks.answer is Answer.COULDNT_CHECK
    assert checks.reason != COULDNT_READ
    assert "tests" not in checks.reason
