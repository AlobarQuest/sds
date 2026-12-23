"""Rule 23: the landlord's GitHub token goes only to GitHub's API, never to the host a commit's
archive comes from, and the archive's address, which holds a token of its own, is in no reason."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.landlord.members_code import GitHubCode, commit_tar
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import (
    ARCHIVE_ADDRESS,
    ARCHIVE_TOKEN,
    COMMIT,
    MEMBERS_FILES,
    REPOSITORY,
    FakeGitHubCode,
    FakeTokens,
    outbound,
)


def test_rule_23_the_archives_host_is_sent_no_token_of_the_landlords():
    tokens, github = FakeTokens(), FakeGitHubCode(MEMBERS_FILES)
    commit_tar(GitHubCode(tokens, outbound(github)), REPOSITORY, COMMIT)
    asked, archive = github.sent[-2:]
    assert asked.headers["Authorization"] == f"Bearer {tokens.token}"
    assert archive.url == ARCHIVE_ADDRESS
    assert set(archive.headers) == {"User-Agent"}
    assert tokens.token not in repr(archive)


@pytest.mark.parametrize(
    "address",
    [ARCHIVE_ADDRESS, ARCHIVE_ADDRESS.replace("github", "elsewhere"), f"{ARCHIVE_ADDRESS}&bad"],
)
def test_rule_23_a_refused_archives_reason_never_holds_its_address(address):
    github = FakeGitHubCode(MEMBERS_FILES, redirect=Reply(302, b"", address))
    github.archive = Reply(500, b"")
    with pytest.raises(VendorFailed) as failed:
        commit_tar(GitHubCode(FakeTokens(), outbound(github)), REPOSITORY, COMMIT)
    assert ARCHIVE_TOKEN not in str(failed.value)
