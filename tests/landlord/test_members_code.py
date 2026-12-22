"""The member's code adapter: a commit's paths, modes, and blob ids from GitHub's git API, and each
blob's content, every reply checked before use, with a token for the one repository."""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.landlord.clients import Repository
from sds.landlord.members_code import GitHubCode
from sds.landlord.vendors import TreeEntry, VendorFailed
from sds.modules.github.branch_writer import blob_id
from tests.landlord.conftest import COMMIT, FakeSender, FakeTokens, outbound

REPOSITORY = Repository("made-up-owner/a-web", 101)


def tree_reply(entries, truncated=False):
    return Reply(200, json.dumps({"tree": entries, "truncated": truncated}).encode())


def entry(path, content=b"x", mode="100644", kind="blob"):
    return {"path": path, "mode": mode, "type": kind, "sha": blob_id(content), "size": len(content)}


def test_a_tree_gives_each_file_and_symlink_and_leaves_out_folders_and_submodules():
    sender = FakeSender(
        tree_reply(
            [
                entry("src", mode="040000", kind="tree"),
                entry("src/a.py", b"a"),
                entry("run", b"r", "100755"),
                entry("link", b"src/a.py", "120000"),
                entry("vendored", mode="160000", kind="commit"),
            ]
        )
    )
    tree = GitHubCode(FakeTokens(), outbound(sender)).tree(REPOSITORY, COMMIT)
    assert tree == {
        "src/a.py": TreeEntry("100644", blob_id(b"a")),
        "run": TreeEntry("100755", blob_id(b"r")),
        "link": TreeEntry("120000", blob_id(b"src/a.py")),
    }
    assert sender.sent[0].url == (
        f"https://api.github.com/repos/made-up-owner/a-web/git/trees/{COMMIT}?recursive=1"
    )


@pytest.mark.parametrize(
    "reply",
    [
        tree_reply([entry("a")], truncated=True),
        tree_reply([entry("../a")]),
        tree_reply([entry(".git/config")]),
        tree_reply([entry("a", mode="100664")]),
        Reply(404, b"{}"),
        Reply(200, b"not json"),
    ],
)
def test_a_tree_not_of_githubs_contract_is_vendor_failed(reply):
    with pytest.raises(VendorFailed):
        GitHubCode(FakeTokens(), outbound(FakeSender(reply))).tree(REPOSITORY, COMMIT)


def test_a_blob_is_fetched_raw_and_must_be_the_one_asked():
    code = GitHubCode(FakeTokens(), outbound(FakeSender(Reply(200, b"content"))))
    assert code.contents(REPOSITORY, [blob_id(b"content")]) == {blob_id(b"content"): b"content"}
    other = GitHubCode(FakeTokens(), outbound(FakeSender(Reply(200, b"other"))))
    with pytest.raises(VendorFailed):
        other.contents(REPOSITORY, [blob_id(b"content")])


def test_each_request_bears_a_token_for_the_one_repository():
    tokens = FakeTokens()
    sender = FakeSender(tree_reply([]))
    GitHubCode(tokens, outbound(sender)).tree(REPOSITORY, COMMIT)
    assert tokens.asked == [REPOSITORY]
    assert sender.sent[0].headers["Authorization"] == f"Bearer {tokens.token}"


def test_one_token_fetches_every_blob():
    tokens = FakeTokens()
    blobs = {blob_id(content): content for content in (b"a", b"b", b"c")}

    def sender(method, url, headers, body, timeout, largest_body=None):
        return Reply(200, blobs[url.rsplit("/", 1)[1]])

    contents = GitHubCode(tokens, outbound(sender)).contents(REPOSITORY, list(blobs))
    assert contents == blobs
    assert tokens.asked == [REPOSITORY]
