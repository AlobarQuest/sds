"""The reads onboarding's readiness checks take: a file at the repository's root at a commit, and a
branch's protection whole; and GitHub's status, held in a read's couldn't check."""

import base64
import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.branch_rule import NO_RULE, BranchRule, Protection
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.reader import CONTENTS

DOCKERFILE = "Dockerfile"
TEXT = "FROM made-up\n"
SENT = {
    "size": len(TEXT),
    "encoding": "base64",
    "content": base64.b64encode(TEXT.encode()).decode(),
}
NOT_FOUND = Reply(404, b'{"message": "Not Found"}')
BRANCH = "/branches/main"
NO_REVIEW = {"required_approving_review_count": 0}


def a_file(path=DOCKERFILE, **changed):
    named = {"type": "file", "name": path, "path": path, "sha": "d" * 40}
    return named | SENT | changed


def on_protection(github, made, protection, *rules):
    """`main` is protected by `protection`, and `rules` are its rulesets' active rules."""
    github.on(f"{made.REPO}{BRANCH}", {"name": "main", "protected": True})
    github.on(f"{made.REPO}{BRANCH}/protection", protection)
    listed = Reply(200, json.dumps(list(rules)).encode())
    github.on(f"{made.REPO}/rules{BRANCH}", listed, per_page=100)


def on_file(github, made, *replies, path=DOCKERFILE):
    github.on(f"{made.REPO}/{CONTENTS}/{path}", *replies, ref=made.COMMIT)


def test_a_file_at_the_commit_gives_its_text(reader, github, made):
    on_file(github, made, a_file())
    answer = reader.text_at(made.COMMIT, DOCKERFILE)
    assert (answer.answer, answer.value) == (Read.THE_ANSWER, TEXT)
    [sent] = github.sent
    assert (sent.path, sent.query) == (f"{made.REPO}/{CONTENTS}/{DOCKERFILE}", {"ref": made.COMMIT})


def test_a_404_at_a_commit_github_shows_is_not_there(reader, github, made):
    on_file(github, made, NOT_FOUND)
    made.on_commit(github, made.COMMIT)
    assert reader.text_at(made.COMMIT, DOCKERFILE).answer is Read.NOT_THERE


def test_a_404_where_github_doesnt_show_the_commit_is_couldnt_check_with_404(reader, github, made):
    on_file(github, made, NOT_FOUND)
    answer = reader.text_at(made.COMMIT, DOCKERFILE)
    assert (answer.answer, answer.status) == (Read.COULDNT_CHECK, 404)


@pytest.mark.parametrize("changed", [{"type": "symlink"}, {"type": "dir"}, {"path": "other"}])
def test_a_reply_that_isnt_that_file_is_couldnt_check(reader, github, made, changed):
    on_file(github, made, a_file(**changed))
    answer = reader.text_at(made.COMMIT, DOCKERFILE)
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.status is None


@pytest.mark.parametrize("path", ["", ".", "..", ".env", "a/b", "../x", "a b", None])
def test_a_path_that_isnt_a_root_files_name_sends_nothing(reader, github, made, path):
    with pytest.raises(ValueError):
        reader.text_at(made.COMMIT, path)
    assert github.sent == []


def test_an_unprotected_branch_has_no_rule_and_requires_no_check(reader, github, made):
    github.on(f"{made.REPO}{BRANCH}", {"name": "main", "protected": False})
    answer = reader.protection("main")
    assert answer.value == Protection(NO_RULE, ())
    assert len(github.sent) == 1


def test_a_protected_branch_gives_its_rule_and_its_required_checks(reader, github, made):
    checks = made.protection("tests", "lint")
    on_protection(
        github, made, {"required_status_checks": checks, "required_pull_request_reviews": NO_REVIEW}
    )
    answer = reader.protection("main")
    assert answer.value == Protection(
        BranchRule(pull_request=True, behind_refused=True),
        (RequiredCheck("lint", made.APP_ID), RequiredCheck("tests", made.APP_ID)),
    )


def test_a_protection_without_status_checks_requires_none(reader, github, made):
    on_protection(github, made, {"required_pull_request_reviews": NO_REVIEW})
    answer = reader.protection("main")
    assert answer.value == Protection(BranchRule(pull_request=True, behind_refused=False), ())


@pytest.mark.parametrize(
    "reviews",
    [
        {"required_approving_review_count": 1},
        NO_REVIEW | {"require_code_owner_reviews": True},
        NO_REVIEW | {"require_last_push_approval": True},
    ],
)
def test_a_protection_that_needs_a_persons_approval_requires_a_review(
    reader, github, made, reviews
):
    on_protection(github, made, {"required_pull_request_reviews": reviews})
    assert reader.protection("main").value.review is True


def test_a_protection_that_doesnt_say_how_many_approvals_is_couldnt_check(reader, github, made):
    on_protection(github, made, {"required_pull_request_reviews": {}})
    assert reader.protection("main").answer is Read.COULDNT_CHECK


def test_a_rulesets_review_and_checks_are_read(reader, github, made):
    check = {"context": "scan"}
    named = {"context": "build", "integration_id": made.APP_ID}
    rules = [
        {"type": "deletion"},
        {"type": "pull_request", "parameters": {"required_approving_review_count": 1}},
        {
            "type": "required_status_checks",
            "parameters": {"required_status_checks": [check, named]},
        },
    ]
    on_protection(github, made, {}, *rules)
    found = reader.protection("main").value
    assert found.review is True
    assert found.required == ()
    assert found.by_ruleset == (RequiredCheck("build", made.APP_ID), RequiredCheck("scan", None))


@pytest.mark.parametrize(
    ("protection", "rule", "refused"),
    [
        ({}, {"type": "pull_request", "parameters": NO_REVIEW}, True),
        (
            {"required_pull_request_reviews": NO_REVIEW},
            {"type": "pull_request", "parameters": NO_REVIEW},
            False,
        ),
        ({"required_pull_request_reviews": NO_REVIEW}, {"type": "merge_queue"}, True),
        ({}, {"type": "deletion"}, False),
    ],
    ids=["a pull request it alone requires", "one both require", "a merge queue", "another rule"],
)
def test_a_ruleset_that_refuses_the_way_sds_merges_is_read(
    reader, github, made, protection, rule, refused
):
    on_protection(github, made, protection, rule)
    assert reader.protection("main").value.merge_refused is refused


def test_a_ruleset_that_needs_no_approval_requires_no_review(reader, github, made):
    on_protection(github, made, {}, {"type": "pull_request", "parameters": NO_REVIEW})
    assert reader.protection("main").value.review is False


@pytest.mark.parametrize(
    "rules",
    [
        [{"type": "pull_request"}],
        [{"type": "required_status_checks", "parameters": {"required_status_checks": [{}]}}],
        [{"type": "deletion"}] * 100,
        ["made-up-text"],
    ],
    ids=["no parameters", "a check with no name", "a whole page", "not a rule"],
)
def test_rulesets_of_another_shape_are_couldnt_check(reader, github, made, rules):
    on_protection(github, made, {}, *rules)
    answer = reader.protection("main")
    assert answer.answer is Read.COULDNT_CHECK
    assert "made-up-text" not in answer.reason


def test_a_protection_github_wont_show_is_couldnt_check_with_its_status(reader, github, made):
    github.on(f"{made.REPO}{BRANCH}", {"name": "main", "protected": True})
    github.on(f"{made.REPO}{BRANCH}/protection", Reply(403, b'{"message": "Must have admin"}'))
    answer = reader.protection("main")
    assert (answer.answer, answer.status, answer.reason) == (
        Read.COULDNT_CHECK,
        403,
        "GitHub answered 403",
    )


def test_a_failure_with_no_reply_holds_no_status(reader, github, made):
    github.raises = OSError("connection reset")
    answer = reader.default_branch()
    assert answer.answer is Read.COULDNT_CHECK
    assert answer.status is None


def test_a_couldnt_check_raised_with_a_status_holds_it():
    assert CouldntCheck("why", status=502).status == 502
    assert CouldntCheck("why").status is None


@pytest.mark.parametrize("status", [True, 99, 600, "403", 4.03])
def test_a_status_is_an_http_status(status):
    with pytest.raises(ValueError, match="status"):
        GitHubAnswer("a read", Read.COULDNT_CHECK, reason="why", status=status)


@pytest.mark.parametrize(("answer", "value"), [(Read.THE_ANSWER, "x"), (Read.NOT_THERE, None)])
def test_only_couldnt_check_holds_a_status(answer, value):
    with pytest.raises(ValueError, match="status"):
        GitHubAnswer("a read", answer, value, status=404)
