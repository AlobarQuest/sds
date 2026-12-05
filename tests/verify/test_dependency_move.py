"""Verify's two checks that a dependency update's candidate moves its dependency as approved: the
base holds the approved old version (D-124), and the commit holds the approved new version
(D-123)."""

import pytest

from sds.checks.result import Answer, Result
from sds.make.candidate import Candidate
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.locked_version_call import ASKED_AT_BASE, ASKED_AT_COMMIT
from sds.propose.dependency import Dependency
from sds.propose.what_it_may_touch import ItemKind
from sds.verify.dependency_move import (
    BASE_HOLDS_OLD,
    COMMIT_HOLDS_NEW,
    LockedRead,
    checked,
    couldnt_check,
    to_read,
)

# Distinctive, so a test can show no name or version text appears in a result.
NAME = "@zz-move-q9/left-pad"
OLD = "7.31.4-zzold"
NEW = "7.32.0-zznew"
OTHER = "7.33.0-zzother"
DEPENDENCY = Dependency(name=NAME, old=OLD, new=NEW)
TEXTS = (NAME, OLD, NEW, OTHER, "zz")
CANDIDATE = Candidate(commit="a" * 40, base="b" * 40)


def at_base(read: Read = Read.THE_ANSWER, version: str | None = OLD) -> GitHubAnswer[str]:
    return _side(ASKED_AT_BASE, read, version)


def at_commit(read: Read = Read.THE_ANSWER, version: str | None = NEW) -> GitHubAnswer[str]:
    return _side(ASKED_AT_COMMIT, read, version)


def _side(asked: str, read: Read, version: str | None) -> GitHubAnswer[str]:
    if read is Read.THE_ANSWER:
        return GitHubAnswer(asked, read, version)
    if read is Read.COULDNT_CHECK:
        return GitHubAnswer(asked, read, reason="the GitHub module couldn't check")
    return GitHubAnswer(asked, read)


def fields(result: Result) -> tuple[str, ...]:
    return (result.check, result.reason, result.examined, *result.notes, str(result))


def assert_holds_no_text(*results: Result) -> None:
    for result in results:
        for field in fields(result):
            assert not [text for text in TEXTS if text in field]


def test_a_move_exactly_as_approved_passes_both():
    base, commit = checked(DEPENDENCY, at_base(), at_commit())
    assert (base.check, base.answer) == (BASE_HOLDS_OLD, Answer.PASSED)
    assert (commit.check, commit.answer) == (COMMIT_HOLDS_NEW, Answer.PASSED)
    assert (base.examined, commit.examined) == ("1 locked version", "1 locked version")


@pytest.mark.parametrize(
    "read",
    [
        at_base(Read.NOT_THERE),
        at_base(version=OTHER),
        at_base(version=f"{OLD}+b"),
        at_base(version=NEW),
    ],
    ids=["not there", "another version", "another build", "the new version"],
)
def test_a_base_that_doesnt_hold_the_approved_old_version_fails(read):
    base, commit = checked(DEPENDENCY, read, at_commit())
    assert (base.answer, commit.answer) == (Answer.FAILED, Answer.PASSED)
    assert_holds_no_text(base, commit)


def test_a_base_that_couldnt_be_read_is_couldnt_check():
    base, commit = checked(DEPENDENCY, at_base(Read.COULDNT_CHECK), at_commit())
    assert (base.answer, commit.answer) == (Answer.COULDNT_CHECK, Answer.PASSED)


@pytest.mark.parametrize(
    "read",
    [
        at_commit(Read.NOT_THERE),
        at_commit(version=OTHER),
        at_commit(version=OLD),
        at_commit(version=f"{NEW}+b"),
    ],
    ids=["not there", "another version", "unchanged", "another build"],
)
def test_a_commit_that_doesnt_hold_the_approved_new_version_fails(read):
    base, commit = checked(DEPENDENCY, at_base(), read)
    assert (base.answer, commit.answer) == (Answer.PASSED, Answer.FAILED)
    assert_holds_no_text(base, commit)


@pytest.mark.parametrize(
    ("old", "new"),
    [(NEW, NEW), (NEW, OLD), (f"{NEW}+a", f"{NEW}+b")],
    ids=["unchanged", "lowered", "build part only"],
)
def test_a_commit_holding_an_approved_new_version_that_isnt_later_fails(old, new):
    dependency = Dependency(name=NAME, old=old, new=new)
    base, commit = checked(dependency, at_base(version=old), at_commit(version=new))
    assert (base.answer, commit.answer) == (Answer.PASSED, Answer.FAILED)
    assert_holds_no_text(base, commit)


def test_a_commit_that_couldnt_be_read_is_couldnt_check():
    base, commit = checked(DEPENDENCY, at_base(), at_commit(Read.COULDNT_CHECK))
    assert (base.answer, commit.answer) == (Answer.PASSED, Answer.COULDNT_CHECK)


def test_couldnt_check_is_both_checks_by_their_names():
    base, commit = couldnt_check("a made-up reason")
    assert (base.check, commit.check) == (BASE_HOLDS_OLD, COMMIT_HOLDS_NEW)
    assert {base.answer, commit.answer} == {Answer.COULDNT_CHECK}
    assert {base.reason, commit.reason} == {"a made-up reason"}


def test_a_candidate_with_a_base_and_a_commit_is_read_at_both_for_the_approved_name():
    assert to_read(DEPENDENCY, CANDIDATE) == LockedRead(NAME, "b" * 40, "a" * 40)


def test_a_candidate_with_no_commit_is_couldnt_check_on_both():
    no_commit = Candidate(statement=((ItemKind.SETTING, "PAGE_SIZE"),))
    results = to_read(DEPENDENCY, no_commit)
    assert type(results) is tuple
    assert [result.answer for result in results] == [Answer.COULDNT_CHECK] * 2
    assert_holds_no_text(*results)


@pytest.mark.parametrize("name", ["Left Pad", "left pad", "@scope", "../zz-q9-left-pad"])
def test_an_approved_name_that_isnt_npms_form_is_couldnt_check_on_both(name):
    dependency = Dependency(name=name, old=OLD, new=NEW)
    results = to_read(dependency, CANDIDATE)
    assert type(results) is tuple
    assert [result.answer for result in results] == [Answer.COULDNT_CHECK] * 2
    for result in results:
        assert name not in str(result)
    assert_holds_no_text(*results)
