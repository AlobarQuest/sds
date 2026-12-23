"""Rule 25, onboarding's branch: the push and the delete act only on the one branch, each says what
it does before it does it, and the delete holds only while the branch's head is the commit."""

import json
from dataclasses import replace

import pytest

from sds.modules.github.onboarding_brancher import permit_for_onboarding, reference_to
from sds.modules.github.pushed_checks import LEFT
from sds.modules.github.repository import API_HOST
from tests.modules.github.branch_delete.conftest import Delete
from tests.modules.github.conftest import OTHER_COMMIT
from tests.modules.github.onboarding_branch.conftest import (
    BRANCH,
    COMMIT,
    READ_REF,
    REFS,
    TESTS,
    exists,
    on_suites,
    suites,
    updates,
)


def writes(github):
    return len([sent for sent in github.sent if sent.method != "GET"])


def test_rule_25_the_branch_is_named_before_its_push_and_before_its_delete(
    pushed_checks, pushes, github
):
    sent_when_said = []

    def says(line):
        sent_when_said.append((line, writes(github), len(updates(github))))

    pushed_checks = replace(pushed_checks, says=says)
    on_suites(github, suites())
    pushed_checks.ran(COMMIT, (TESTS,))
    (pushing, *sent), (deleting, _, deletes) = sent_when_said
    assert (pushing, sent) == (f"push the branch {BRANCH} at {COMMIT}", [0, 0])
    assert (deleting, deletes) == (f"delete the branch {BRANCH} at {COMMIT}", 0)
    [update] = updates(github)
    [ref] = update["variables"]["input"]["refUpdates"]
    assert (ref["name"], ref["beforeOid"]) == (f"refs/heads/{BRANCH}", COMMIT)


def test_rule_25_a_branch_whose_head_moved_is_left(pushed_checks, pushes, github, made, around):
    refused = {"data": {"updateRefs": None}, "errors": [{"message": "made up"}]}
    github.on("/graphql", Delete.repository(), refused)
    github.on(READ_REF, made.ref(OTHER_COMMIT, BRANCH))
    on_suites(github, suites())
    pushed_checks.ran(COMMIT, (TESTS,))
    assert LEFT in around.said[-1] and BRANCH in around.said[-1]


def test_rule_25_a_branch_that_already_holds_another_commit_is_left_and_said_to_be(
    pushed_checks, github, made, around
):
    github.on(REFS, exists())
    github.on(READ_REF, made.ref(OTHER_COMMIT, BRANCH))
    on_suites(github, suites())
    pushed_checks.ran(COMMIT, (TESTS,))
    assert updates(github) == []
    assert LEFT in around.said[-1] and BRANCH in around.said[-1]


def test_rule_25_the_push_sends_one_reference_with_no_new_commit(brancher, github):
    brancher.push(COMMIT)
    [sent] = [sent for sent in github.sent if sent.method == "POST"]
    assert sent.path == REFS
    assert json.loads(sent.body) == {"ref": f"refs/heads/{BRANCH}", "sha": COMMIT}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", REFS, reference_to("main", COMMIT)),
        ("POST", REFS, reference_to(BRANCH, OTHER_COMMIT)),
        ("PATCH", f"{REFS}/heads/{BRANCH}", reference_to(BRANCH, COMMIT)),
        ("DELETE", f"{REFS}/heads/{BRANCH}", None),
    ],
)
def test_rule_25_the_permit_refuses_every_other_request(repository, method, path, body):
    permit = permit_for_onboarding(repository, COMMIT)
    assert permit("POST", API_HOST, REFS) is True
    assert permit.allows(method, path, body) is False
