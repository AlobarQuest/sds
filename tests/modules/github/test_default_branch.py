"""The parse of GitHub's replies for a repository's default branch and a branch's ref, which the
writer and the reader share. Each wrong shape raises `CouldntCheck` with its fixed reason."""

import pytest

from sds.modules.github.answers import CouldntCheck
from sds.modules.github.default_branch import (
    HOLDS_THE_TOKEN,
    NOT_A_BRANCH,
    OTHER_REF,
    a_default_branch,
    default_branch_text,
    ref_commit,
)

COMMIT = "a" * 40


def ref(commit: str | None = COMMIT, branch: str = "main", kind: str = "commit"):
    return {"ref": f"refs/heads/{branch}", "object": {"type": kind, "sha": commit}}


def test_the_default_branch_is_read_from_the_repository():
    name = default_branch_text({"full_name": "example-owner/example-app", "default_branch": "dev"})
    assert a_default_branch(name) == "dev"


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ({}, "GitHub's reply has no default_branch"),
        ({"default_branch": None}, "GitHub's default_branch isn't text"),
        ({"default_branch": ""}, "GitHub's default_branch isn't text"),
        ({"default_branch": ["main"]}, "GitHub's default_branch isn't text"),
    ],
)
def test_a_default_branch_that_isnt_text_is_couldnt_check(body, reason):
    with pytest.raises(CouldntCheck) as refused:
        default_branch_text(body)
    assert str(refused.value) == reason


@pytest.mark.parametrize("name", ["../other-app", "main\n", "a..b", "-x", ".hidden", "x y"])
def test_a_default_branch_that_isnt_a_branchs_name_is_couldnt_check(name):
    with pytest.raises(CouldntCheck) as refused:
        a_default_branch(name)
    assert str(refused.value) == NOT_A_BRANCH
    assert name not in str(refused.value)


def test_the_reason_for_a_name_holding_the_token_never_names_it():
    assert HOLDS_THE_TOKEN == "GitHub's default_branch holds the token"


def test_a_ref_gives_the_commit_it_names():
    assert ref_commit(ref(), "main") == COMMIT


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (ref(branch="other"), OTHER_REF),
        ({**ref(), "ref": "refs/tags/main"}, OTHER_REF),
        ({**ref(), "ref": None}, "GitHub's ref isn't text"),
        ({"object": ref()["object"]}, "GitHub's reply has no ref"),
        ({"ref": "refs/heads/main"}, "GitHub's reply has no object"),
        ({"ref": "refs/heads/main", "object": None}, "GitHub's reply has no type"),
        (ref(kind="tag"), "GitHub's type isn't one it documents"),
        (ref(commit="A" * 40), "GitHub's sha isn't a commit"),
        (ref(commit="a" * 39), "GitHub's sha isn't a commit"),
        (ref(commit=None), "GitHub's sha isn't a commit"),
    ],
)
def test_a_ref_of_the_wrong_shape_is_couldnt_check(body, reason):
    with pytest.raises(CouldntCheck) as refused:
        ref_commit(body, "main")
    assert str(refused.value) == reason


def test_a_ref_reason_never_repeats_the_branch():
    with pytest.raises(CouldntCheck) as refused:
        ref_commit(ref(branch="made-up-branch"), "main")
    assert "made-up-branch" not in str(refused.value)
