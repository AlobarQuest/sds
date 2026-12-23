"""Rule 30: GitHub's archive of a commit is checked before it's used. One that isn't exactly the
files the commit's tree names, holds a path or a link a launch doesn't take, grows past a cap, or is
at another address refuses the whole copy, before anything is written."""

import gzip
import tarfile

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.landlord import commit_archive
from sds.landlord.members_code import LARGEST_ARCHIVE, GitHubCode, commit_tar
from sds.landlord.vendors import VendorFailed
from tests.fakes.github.conftest import archive_entry, archive_of
from tests.landlord.conftest import (
    ARCHIVE_ADDRESS,
    COMMIT,
    REPOSITORY,
    FakeGitHubCode,
    FakeTokens,
    outbound,
)

FILES = {
    "README.md": ("100644", b"made-up readme\n"),
    "src/app.py": ("100755", b"made up\n"),
    "link": ("120000", b"src/app.py"),
}


def refused(github, match):
    """Asks for a copy, which is refused with a reason that matches, and gives the reason."""
    with pytest.raises(VendorFailed, match=match) as failed:
        commit_tar(GitHubCode(FakeTokens(), outbound(github)), REPOSITORY, COMMIT)
    return str(failed.value)


def without(path):
    return {each: entry for each, entry in FILES.items() if each != path}


def test_rule_30_the_archive_these_tests_change_is_copied_as_it_is():
    commit_tar(GitHubCode(FakeTokens(), outbound(FakeGitHubCode(FILES))), REPOSITORY, COMMIT)


@pytest.mark.parametrize(
    "archived",
    [
        without("README.md"),
        without("link"),
        FILES | {"README.md": ("100644", b"changed")},
        FILES | {"link": ("120000", b"/etc/passwd")},
        FILES | {"link": ("100644", b"src/app.py")},
        FILES | {"README.md": ("120000", b"made-up readme\n")},
    ],
    ids=["missing", "link missing", "changed", "link changed", "link as file", "file as link"],
)
def test_rule_30_a_missing_or_changed_file_refuses_the_copy(archived):
    github = FakeGitHubCode(FILES, archive_of(archived))
    refused(github, "leaves out or changes a file")
    assert len(github.sent) == 3


@pytest.mark.parametrize(
    ("entry", "reason"),
    [
        (archive_entry("extra", content=b"x"), "a file the commit doesn't"),
        (archive_entry("extra", "120000", b"README.md"), "a file the commit doesn't"),
        (archive_entry("README.md", content=b"made-up readme\n"), "a file twice"),
        (archive_entry("../README.md"), "isn't one a launch takes"),
        (archive_entry("src/../../x"), "isn't one a launch takes"),
        (archive_entry("/etc/x"), "isn't one a launch takes"),
        (archive_entry(".git/config"), "isn't one a launch takes"),
        (archive_entry("../x", "040000"), "isn't one a launch takes"),
        (archive_entry("x", name="other/x"), "isn't all in one folder"),
        (archive_entry("x", name="/etc/passwd"), "isn't all in one folder"),
    ],
)
def test_rule_30_an_extra_file_or_a_path_a_launch_doesnt_take_refuses_the_copy(entry, reason):
    refused(FakeGitHubCode(FILES, archive_of(FILES, entry)), reason)


@pytest.mark.parametrize("kind", [tarfile.LNKTYPE, tarfile.CHRTYPE, tarfile.FIFOTYPE])
def test_rule_30_a_hard_link_or_a_device_refuses_the_copy(kind):
    entry = archive_entry("README.md", type=kind, linkname="/etc/passwd", size=0)
    github = FakeGitHubCode(FILES, archive_of(without("README.md"), entry))
    refused(github, "isn't a file, a symlink, or a folder")


def test_rule_30_a_sparse_file_refuses_the_copy_whatever_size_it_claims():
    sparse = {"GNU.sparse.map": "0,1", "GNU.sparse.size": str(2**40)}
    entry = archive_entry("README.md", content=b"x", pax_headers=sparse)
    github = FakeGitHubCode(FILES, archive_of(without("README.md"), entry))
    refused(github, "isn't a file, a symlink, or a folder")


@pytest.mark.parametrize(
    "archive",
    [b"", b"not gzip", gzip.compress(b"not a tar" * 100), archive_of(FILES)[:-40]],
    ids=["empty", "not gzip", "not a tar", "cut short"],
)
def test_rule_30_an_archive_that_cant_be_read_refuses_the_copy(archive):
    refused(FakeGitHubCode(FILES, archive), "can't be read")


def test_rule_30_an_archive_is_unpacked_no_further_than_its_cap(monkeypatch):
    monkeypatch.setattr(commit_archive, "MOST_UNPACKED", 1024 * 1024)
    read, unpack = [], gzip.GzipFile.read

    def counted(self, size=-1):
        content = unpack(self, size)
        read.append(len(content))
        return content

    monkeypatch.setattr(gzip.GzipFile, "read", counted)
    large = FILES | {"README.md": ("100644", bytes(8 * 1024 * 1024))}
    refused(FakeGitHubCode(FILES, archive_of(large)), "unpacks to more than 1048576 bytes")
    assert sum(read) < 1.1 * 1024 * 1024


def test_rule_30_an_archive_with_too_many_entries_refuses_the_copy(monkeypatch):
    monkeypatch.setattr(commit_archive, "MOST_ENTRIES", 10)
    folders = [archive_entry(f"folder-{n}", "040000") for n in range(10)]
    refused(FakeGitHubCode(FILES, archive_of(FILES, *folders)), "more than 10 entries")


def test_rule_30_the_download_is_asked_for_with_its_cap():
    github = FakeGitHubCode(FILES)
    commit_tar(GitHubCode(FakeTokens(), outbound(github)), REPOSITORY, COMMIT)
    assert github.caps[ARCHIVE_ADDRESS] == LARGEST_ARCHIVE


@pytest.mark.parametrize(
    "address",
    [
        "https://elsewhere.example.test/archive?token=x",
        "https://codeload.github.com.example.test/archive?token=x",
        "https://api.github.com/archive",
        "http://codeload.github.com/archive?token=x",
        "https://codeload.github.com:8443/archive",
        "https://user@codeload.github.com/archive",
        "https://codeload.github.com@elsewhere.example.test/archive",
        "//codeload.github.com/archive",
        "/archive",
        "https://[codeload.github.com/archive",
        "https://codeload.github.com/archive?token",
        "",
        None,
    ],
)
def test_rule_30_an_address_not_on_githubs_archive_host_is_never_asked(address):
    github = FakeGitHubCode(FILES, redirect=Reply(302, b"", address))
    refused(github, "address|redirect")
    assert len(github.sent) == 2


@pytest.mark.parametrize("reply", [Reply(200, b"x"), Reply(404, b""), Reply(301, b"", "/x")])
def test_rule_30_an_answer_that_isnt_the_archives_redirect_refuses_the_copy(reply):
    github = FakeGitHubCode(FILES, redirect=reply)
    refused(github, "GitHub")
    assert len(github.sent) == 2


@pytest.mark.parametrize("reply", [Reply(404, b""), Reply(302, b"", ARCHIVE_ADDRESS)])
def test_rule_30_an_archive_host_that_gives_no_archive_refuses_the_copy(reply):
    github = FakeGitHubCode(FILES)
    github.archive = reply
    refused(github, "archive")
    assert len(github.sent) == 3
