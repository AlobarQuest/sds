"""The member's code adapter's compare: whether a commit is on a branch, by GitHub's compare of the
branch with the commit, with a token for the one repository. The commit is on the branch when it's
the branch's head or behind it; ahead or diverged, it isn't."""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.landlord.clients import Repository
from sds.landlord.members_code import GitHubCode
from tests.landlord.conftest import COMMIT, OTHER_COMMIT, FakeSender, FakeTokens, outbound

REPOSITORY = Repository("made-up-owner/a-web", 101)


def compared(status, merge_base=COMMIT):
    body = {"status": status, "merge_base_commit": {"sha": merge_base}}
    return Reply(200, json.dumps(body).encode())


def is_on_branch(reply, branch="main", tokens=None):
    sender = FakeSender(reply)
    code = GitHubCode(tokens or FakeTokens(), outbound(sender))
    return code.is_on_branch(REPOSITORY, branch, COMMIT), sender


@pytest.mark.parametrize("status", ["identical", "behind"])
def test_the_branchs_head_or_a_commit_behind_it_is_on_the_branch(status):
    on, sender = is_on_branch(compared(status))
    assert on is True
    [sent] = sender.sent
    assert (sent.method, sent.url) == (
        "GET",
        f"https://api.github.com/repos/made-up-owner/a-web/compare/main...{COMMIT}?per_page=1",
    )


@pytest.mark.parametrize("status", ["ahead", "diverged"])
def test_a_commit_ahead_of_the_branch_or_diverged_from_it_isnt_on_it(status):
    assert is_on_branch(compared(status, OTHER_COMMIT))[0] is False


def test_a_branch_with_a_folder_in_its_name_is_compared_by_its_whole_name():
    _, sender = is_on_branch(compared("behind"), branch="release/made-up")
    assert f"/compare/release/made-up...{COMMIT}" in sender.sent[0].url


def test_the_compare_bears_a_token_for_the_one_repository():
    tokens = FakeTokens()
    _, sender = is_on_branch(compared("identical"), tokens=tokens)
    assert sender.sent[0].headers["Authorization"] == f"Bearer {tokens.token}"
    assert tokens.asked == [REPOSITORY]
