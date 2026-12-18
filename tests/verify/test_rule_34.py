"""Rule 34: Make can't change what Verify checks. The kind check is picked from the proposal
version's kind alone, before the candidate is read, so nothing in the candidate picks, skips, or
tunes it. A dependency update's two checks of its move come from the approved version's dependency
alone, and a candidate can't leave them out. And a candidate that changes what the member's own
checks run, a workflow file or a script in npm's manifest, fails."""

import json
from dataclasses import replace

import pytest

from sds.checks.result import Answer, combine
from sds.checks.run_check import Found
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import SecretValue
from sds.make.candidate import Candidate
from sds.members_and_directives.kinds_of_change import KINDS_OF_CHANGE
from sds.modules.github import scripts_call
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.locked_version_call import ASKED_AT_BASE, ASKED_AT_COMMIT
from sds.modules.github.reader import LOCK_FILE, MANIFEST, GitHubReader
from sds.modules.github.repository import Repository
from sds.propose.dependency import Dependency
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.record.secret_samples import SECRET_SAMPLES
from sds.verify import checks_untouched
from sds.verify.dependency_kinds import KIND_CHECKS
from sds.verify.dependency_move import (
    BASE_HOLDS_OLD,
    COMMIT_HOLDS_NEW,
    LockedRead,
    checked,
    to_read,
)
from sds.verify.kind_check import KindCheck, KindChecks, check_kind
from sds.verify.touched_files import check_touched_files
from tests.modules.github.conftest import MADE_UP_TOKEN, TIMEOUT, FakeGitHub, Made
from tests.verify.conftest import CANDIDATES, FIRST, KINDS, SECOND, Recording, of_kind, result_of


def answer(kind: str, candidate: Candidate, checks: KindChecks) -> Answer:
    return result_of(check_kind(of_kind(kind), candidate, checks)).answer


def test_rule_34_candidates_that_differ_run_the_same_check_for_the_same_version():
    first, second = Recording(), Recording()
    checks = KindChecks(KINDS, [KindCheck(FIRST, first), KindCheck(SECOND, second)])
    for candidate in CANDIDATES:
        assert answer(FIRST.name, candidate, checks) is Answer.PASSED
    assert first.seen == list(CANDIDATES)
    assert second.seen == []


def test_rule_34_a_candidate_naming_another_kind_doesnt_pick_its_check():
    first, second = Recording(), Recording(Found(1, "made-up things", ("not of its kind",)))
    checks = KindChecks(KINDS, [KindCheck(FIRST, first), KindCheck(SECOND, second)])
    naming_second = CANDIDATES[2]
    assert answer(FIRST.name, naming_second, checks) is Answer.PASSED
    assert answer(SECOND.name, naming_second, checks) is Answer.FAILED
    assert first.seen == [naming_second]
    assert second.seen == [naming_second]


@pytest.mark.parametrize("candidate", CANDIDATES)
def test_rule_34_no_candidate_skips_the_check(candidate):
    failing = Recording(Found(1, "made-up things", ("not of its kind",)))
    checks = KindChecks(KINDS, [KindCheck(FIRST, failing)])
    assert answer(FIRST.name, candidate, checks) is Answer.FAILED
    assert failing.seen == [candidate]


def test_rule_34_the_check_is_picked_from_the_kind_alone_before_the_candidate_is_read():
    order: list[object] = []

    def reads(version: ProposalVersion, candidate: Candidate) -> Found:
        order.append(candidate)
        return Found(1, "made-up things")

    checks = KindChecks(KINDS, [KindCheck(FIRST, reads)])
    picked = checks.picked

    def picks(*given: str) -> object:
        order.append(given)
        return picked(*given)

    vars(checks)["picked"] = picks
    for candidate in CANDIDATES:
        order.clear()
        assert answer(FIRST.name, candidate, checks) is Answer.PASSED
        assert order == [(FIRST.name,), candidate]


UPDATE = Dependency(name="left-pad", old="1.2.3", new="1.4.0")


@pytest.mark.parametrize("kind", list(KINDS_OF_CHANGE))
def test_rule_34_a_dependency_kinds_check_reads_the_approved_version_alone(kind):
    version = replace(of_kind(kind.name), dependency=UPDATE)
    answers = [check_kind(version, each, KIND_CHECKS) for each in CANDIDATES]
    assert answers == [answers[0]] * len(CANDIDATES)
    no_dependency = replace(version, dependency=None)
    for candidate in CANDIDATES:
        result = result_of(check_kind(no_dependency, candidate, KIND_CHECKS))
        assert result.answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize("candidate", CANDIDATES)
def test_rule_34_no_candidate_skips_or_passes_the_dependency_checks(candidate):
    """A candidate with no base and commit can't be read, so both checks are couldn't check: never
    left out, and never passed. Any other candidate is read, and what each check compares with is
    the approved version's."""
    results = to_read(UPDATE, candidate)
    if candidate.commit is None:
        assert type(results) is tuple
        assert [result.check for result in results] == [BASE_HOLDS_OLD, COMMIT_HOLDS_NEW]
        assert {result.answer for result in results} == {Answer.COULDNT_CHECK}
    else:
        assert results == LockedRead(UPDATE.name, candidate.base, candidate.commit)


def test_rule_34_what_the_dependency_checks_compare_with_comes_from_the_approved_version():
    reads = (
        GitHubAnswer(ASKED_AT_BASE, Read.THE_ANSWER, "1.2.3"),
        GitHubAnswer(ASKED_AT_COMMIT, Read.THE_ANSWER, "1.4.0"),
    )
    passed = checked(UPDATE, *reads)
    assert [result.answer for result in passed] == [Answer.PASSED] * 2
    another = Dependency(name="left-pad", old="1.2.3", new="1.5.0")
    assert [result.answer for result in checked(another, *reads)] == [
        Answer.PASSED,
        Answer.FAILED,
    ]


# What the member's own checks run: a candidate can't change it.


def manifest(dependency_version="1.0.0", test_script="vitest run"):
    return json.dumps(
        {"scripts": {"test": test_script}, "dependencies": {"left-pad": dependency_version}}
    )


def scripts_read(at_base: str, at_commit: str) -> GitHubAnswer[bool]:
    """The GitHub module's scripts read, over a fake GitHub whose manifest at the base and at the
    commit hold `at_base` and `at_commit`."""
    github = FakeGitHub()
    for commit, text in ((Made.COMMIT, at_base), (Made.OTHER_COMMIT, at_commit)):
        Made.on_manifest(github, commit, Made.manifest_contents(text))
    reader = GitHubReader(
        Repository("example-owner", "example-app"),
        SecretValue(MADE_UP_TOKEN),
        Outbound(github, sleep=lambda _: None),
        timeout=TIMEOUT,
    )
    return scripts_call.read(reader, Made.COMMIT, Made.OTHER_COMMIT)


@pytest.mark.parametrize(
    "paths",
    [
        {"app/menu.py", ".github/workflows/ci.yml"},
        {".github/actions/setup/action.yml"},
        {".github", "app/menu.py"},
        {".github/workflows/ci.yml", MANIFEST},
    ],
)
def test_rule_34_a_candidate_that_changes_a_workflow_file_fails_naming_it(paths):
    assert not checks_untouched.asks_for_scripts(paths)
    result = checks_untouched.check_checks_untouched(paths, None)
    named = ", ".join(sorted(path for path in paths if path.startswith(".github")))
    assert (result.answer, result.reason) == (
        Answer.FAILED,
        f"{checks_untouched.CHANGES_WORKFLOWS}: {named}",
    )


def test_rule_34_a_workflow_file_on_the_approved_list_still_fails():
    workflow = ".github/workflows/ci.yml"
    approved = WhatItMayTouch(((ItemKind.FILE_PATH, workflow),))
    touched = check_touched_files(approved, frozenset({workflow}))
    untouched = checks_untouched.check_checks_untouched({workflow}, None)
    assert touched.answer is Answer.PASSED
    assert untouched.answer is Answer.FAILED
    assert workflow in untouched.reason
    assert combine("Verify", [touched, untouched]).answer is Answer.FAILED


def test_rule_34_a_workflow_files_name_never_repeats_a_secrets_shape():
    kind, value = SECRET_SAMPLES[2]
    result = checks_untouched.check_checks_untouched({f".github/{value}.yml"}, None)
    assert result.answer is Answer.FAILED
    assert value not in result.reason
    assert f".github/<{kind}>.yml" in result.reason


def test_rule_34_a_candidate_that_changes_a_script_fails_naming_the_manifest():
    paths = {MANIFEST, "app/menu.py"}
    assert checks_untouched.asks_for_scripts(paths)
    read = scripts_read(manifest(), manifest(test_script="true"))
    result = checks_untouched.check_checks_untouched(paths, read)
    assert (result.answer, result.reason) == (Answer.FAILED, checks_untouched.CHANGES_SCRIPTS)
    assert MANIFEST in result.reason


def test_rule_34_a_manifest_whose_only_change_is_a_dependencys_version_passes():
    read = scripts_read(manifest(), manifest(dependency_version="1.1.0"))
    result = checks_untouched.check_checks_untouched({MANIFEST, LOCK_FILE}, read)
    assert result.answer is Answer.PASSED


@pytest.mark.parametrize("paths", [{"app/menu.py"}, {"app/.github/notes.md"}, {f"app/{MANIFEST}"}])
def test_rule_34_a_candidate_that_touches_neither_passes_with_no_scripts_read(paths):
    assert not checks_untouched.asks_for_scripts(paths)
    assert checks_untouched.check_checks_untouched(paths, None).answer is Answer.PASSED


def test_rule_34_a_scripts_read_that_couldnt_check_is_never_passed():
    unread = GitHubAnswer(scripts_call.ASKED, Read.COULDNT_CHECK, reason="made up")
    result = checks_untouched.check_checks_untouched({MANIFEST}, unread)
    assert result.answer is Answer.COULDNT_CHECK


def test_rule_34_a_workflow_files_name_never_repeats_an_assigned_secret():
    value = "9f86d081" + "884c7d65" + "9a2feaa0" + "c55ad015"
    result = checks_untouched.check_checks_untouched({".github/API" + "_KEY=" + value}, None)
    assert result.answer is Answer.FAILED
    assert value not in result.reason
