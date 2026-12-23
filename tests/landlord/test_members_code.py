"""The member's code adapter: a commit's paths, modes, and blob ids from GitHub's git API, and its
files' content from one archive, every reply checked before use, with a token for the one
repository. `commit_archive/` holds what refuses an archive."""

import io
import json
import tarfile

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.landlord.members_code import MOST_FETCHED_ALONE, GitHubCode, commit_tar
from sds.landlord.vendors import TreeEntry, VendorFailed
from sds.modules.github.branch_writer import blob_id
from tests.fakes.github.conftest import archive_of
from tests.landlord.conftest import (
    COMMIT,
    REPOSITORY,
    FakeGitHubCode,
    FakeSender,
    FakeTokens,
    outbound,
)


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


def test_each_request_bears_a_token_for_the_one_repository():
    tokens = FakeTokens()
    sender = FakeSender(tree_reply([]))
    GitHubCode(tokens, outbound(sender)).tree(REPOSITORY, COMMIT)
    assert tokens.asked == [REPOSITORY]
    assert sender.sent[0].headers["Authorization"] == f"Bearer {tokens.token}"


def copied(github, **where):
    """Each entry of the tar `commit_tar` gives, by its name."""
    copy = commit_tar(GitHubCode(FakeTokens(), outbound(github)), REPOSITORY, COMMIT, **where)
    held = {}
    with tarfile.open(fileobj=io.BytesIO(copy)) as tar:
        for each in tar:
            content = tar.extractfile(each) if each.isreg() else None
            held[each.name] = (each.mode, content.read()) if content else each.linkname
    return held


def test_three_thousand_files_are_copied_with_three_requests():
    files = {f"src/{n % 50}/{n}.txt": ("100644", f"made up {n}".encode()) for n in range(3000)}
    github = FakeGitHubCode(files)
    assert copied(github) == {path: (0o644, content) for path, (_, content) in files.items()}
    assert len(github.sent) == 3


def test_a_copy_has_gits_modes_symlinks_and_long_paths():
    long, target = "made-up/" * 30 + "file", b"../" * 50 + b"caf\xc3\xa9"
    files = {
        "bin/run": ("100755", b"run"),
        "caf\u00e9": ("100644", b"plain"),
        long: ("100644", b"long"),
        "link": ("120000", target),
    }
    assert copied(FakeGitHubCode(files)) == {
        "bin/run": (0o755, b"run"),
        "caf\u00e9": (0o644, b"plain"),
        long: (0o644, b"long"),
        "link": target.decode(),
    }


def test_a_copy_of_one_folder_holds_that_folders_files_alone():
    files = {"app/a": ("100644", b"a"), "apple": ("100644", b"b"), "c": ("100644", b"c")}
    assert copied(FakeGitHubCode(files), under="app", into="work") == {
        "work": "",
        "work/a": (0o644, b"a"),
    }


def with_attributes(left):
    """A commit whose `.gitattributes` leaves `left` files out of GitHub's archive."""
    files = {".gitattributes": ("100644", b"left-* export-ignore\n")}
    return files | {f"left-{n}": ("100644", f"made up {n}".encode()) for n in range(left)}


def test_the_few_files_a_gitattributes_leaves_out_or_rewrites_are_fetched_alone():
    files = with_attributes(MOST_FETCHED_ALONE - 1) | {"version": ("100644", b"$Format:%H$")}
    archived = {".gitattributes": files[".gitattributes"], "version": ("100644", COMMIT.encode())}
    github = FakeGitHubCode(files, archive_of(archived))
    assert copied(github) == {path: (0o644, content) for path, (_, content) in files.items()}
    assert len(github.sent) == 3 + MOST_FETCHED_ALONE


def test_a_file_fetched_alone_must_be_the_blob_the_tree_names():
    files = with_attributes(1)
    github = FakeGitHubCode(files, archive_of({".gitattributes": files[".gitattributes"]}))
    github.blobs = dict.fromkeys(github.blobs, b"other")
    with pytest.raises(VendorFailed, match="isn't the one asked"):
        copied(github)


def test_more_files_than_the_cap_left_out_refuse_the_copy_and_none_is_fetched_alone():
    files = with_attributes(MOST_FETCHED_ALONE + 1)
    github = FakeGitHubCode(files, archive_of({".gitattributes": files[".gitattributes"]}))
    with pytest.raises(VendorFailed, match=r"\.gitattributes .* more than 32 files"):
        copied(github)
    assert len(github.sent) == 3


def test_files_left_out_of_the_archive_past_the_folder_asked_for_change_nothing():
    files = with_attributes(MOST_FETCHED_ALONE + 1) | {"app/a": ("100644", b"a")}
    archived = {path: files[path] for path in (".gitattributes", "app/a")}
    github = FakeGitHubCode(files, archive_of(archived))
    assert copied(github, under="app") == {"a": (0o644, b"a")}
    assert len(github.sent) == 3


def test_a_commit_with_no_files_asks_for_no_archive():
    github = FakeGitHubCode({})
    assert copied(github) == {}
    assert len(github.sent) == 1
