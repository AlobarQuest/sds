"""The member's code adapter: a commit's files from GitHub's git API, with a token from the
landlord's GitHub App that can only read the one repository (rule 25), through the outbound guard.
The token goes only into the Authorization header; it never reaches a launch (rule 23).

- The tree: `GET /repos/{owner}/{name}/git/trees/{commit}?recursive=1`, answered `200` with every
  path, git's mode, and its blob id, not truncated. A submodule's entry is left out, as GitHub's
  own tarball leaves out its files; a folder's entry is implied by its files.
- The archive: `GET /repos/{owner}/{name}/tarball/{commit}`, answered `302` with the archive's
  address, which holds a short-lived token of GitHub's own. It's followed once, over https, and
  only to `ARCHIVE_HOST`; the landlord's token isn't sent there. The download is capped at
  `LARGEST_ARCHIVE` as it's read, and `commit_archive` checks the archive against the tree.
- A blob: `GET /repos/{owner}/{name}/git/blobs/{blob}` as raw bytes, whose git blob id must be the
  one asked (rule 30). Only a commit with a `.gitattributes` needs one: it can have GitHub leave a
  file out of the archive or rewrite it. At most `MOST_FETCHED_ALONE` such files are fetched, each
  on its own; past that, or for a commit with no `.gitattributes`, the copy is refused.

- A compare: `GET /repos/{owner}/{name}/compare/{branch}...{commit}`, answered `200` with its
  `status` and its `merge_base_commit`. The commit is on the branch when it's the branch's head or
  behind it: `identical` or `behind`, with the commit itself as the merge base. `ahead` or
  `diverged` isn't; any other status, or an `identical` or `behind` whose merge base isn't the
  commit, isn't GitHub's contract.

`commit_tar` gives a commit's files, or those in one of its folders, as a tar: a launch's copy of
the member, or a migration's build context.

A commit past `MOST_FILES` files or `MOST_BYTES` bytes isn't fetched. Anything else raises
`VendorFailed`, whose reason never holds GitHub's text or the token.
"""

import io
import tarfile
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Final
from urllib.parse import parse_qsl, quote, urlsplit

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch_read import is_a_writers_path
from sds.identity_and_secrets.outbound import (
    NoAnswer,
    Outbound,
    Redirected,
    Refused,
    Reply,
    get_permit_for,
)
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.clients import Repository
from sds.landlord.commit_archive import MOST_BYTES, MOST_FILES, SYMLINK_MODE, files_in
from sds.landlord.github_app import GITHUB, HEADERS
from sds.landlord.vendors import MembersCode, TokenIssuer, TreeEntry, VendorFailed
from sds.modules.github.branch_writer import FILE_MODES, blob_id

TIMEOUT: Final = 60.0
# The one host GitHub redirects a request for a repository's archive to.
ARCHIVE_HOST: Final = "codeload.github.com"
# Seconds: an archive at its cap is far larger than any other reply.
ARCHIVE_TIMEOUT: Final = 120.0
# The most a commit's files hold, when none packs any smaller, with room for the entries' headers.
LARGEST_ARCHIVE: Final = MOST_BYTES + 16 * 1024 * 1024
# Enough for the files a repository usually marks, and few enough to stay a small, fixed number.
MOST_FETCHED_ALONE: Final = 32
FETCHES_AT_ONCE: Final = 8
ATTRIBUTES: Final = ".gitattributes"
RAW: Final = HEADERS | {"Accept": "application/vnd.github.raw+json"}
ON_BRANCH: Final = frozenset({"identical", "behind"})
OFF_BRANCH: Final = frozenset({"ahead", "diverged"})


class GitHubCode:
    def __init__(self, tokens: TokenIssuer, outbound: Outbound) -> None:
        self._tokens = tokens
        self._outbound = outbound

    def __repr__(self) -> str:
        return "GitHubCode()"

    def tree(self, repository: Repository, commit: str) -> dict[str, TreeEntry]:
        path = f"/repos/{repository.full_name}/git/trees/{commit}"
        token = self._tokens.read_token_for(repository).token
        given = object_from(self._get(token, path, HEADERS, query=(("recursive", "1"),)))
        entries = (given or {}).get("tree")
        if given is None or given.get("truncated") is not False or not isinstance(entries, list):
            raise VendorFailed("GitHub's tree isn't one whole list of the commit's paths")
        tree = dict(_entry(each) for each in entries if _is_a_file(each))
        if len(tree) > MOST_FILES:
            raise VendorFailed(f"the commit holds more than {MOST_FILES} files")
        if sum(each.get("size", 0) for each in entries if _is_a_file(each)) > MOST_BYTES:
            raise VendorFailed(f"the commit's files hold more than {MOST_BYTES} bytes")
        return tree

    def contents(
        self,
        repository: Repository,
        commit: str,
        tree: Mapping[str, TreeEntry],
        *,
        under: str = "",
    ) -> dict[str, bytes]:
        wanted = {path for path in tree if not under or path.startswith(f"{under}/")}
        if not wanted:
            return {}
        token = self._tokens.read_token_for(repository).token
        found = files_in(self._archive(repository, token, commit), tree)
        contents = {path: found[path] for path in wanted & found.keys()}
        left = wanted - contents.keys()
        if not left:
            return contents
        if not any(path.rsplit("/", 1)[-1] == ATTRIBUTES for path in tree):
            raise VendorFailed("GitHub's archive leaves out or changes a file the commit holds")
        if len(left) > MOST_FETCHED_ALONE:
            raise VendorFailed(
                "the commit's .gitattributes leaves out of GitHub's archive, or changes in it, "
                f"more than {MOST_FETCHED_ALONE} files"
            )

        def fetched(path: str) -> tuple[str, bytes]:
            return path, self._blob(repository, token, tree[path].blob)

        with ThreadPoolExecutor(FETCHES_AT_ONCE) as pool:
            return contents | dict(pool.map(fetched, left))

    def is_on_branch(self, repository: Repository, branch: str, commit: str) -> bool:
        path = f"/repos/{repository.full_name}/compare/{quote(branch)}...{commit}"
        token = self._tokens.read_token_for(repository).token
        given = object_from(self._get(token, path, HEADERS, query=(("per_page", "1"),))) or {}
        status, base = given.get("status"), given.get("merge_base_commit")
        if not isinstance(status, str):
            raise VendorFailed("GitHub's compare gives no status")
        if status in OFF_BRANCH:
            return False
        if status not in ON_BRANCH or not isinstance(base, dict) or base.get("sha") != commit:
            raise VendorFailed("GitHub's compare isn't one of the commit with the branch")
        return True

    def _blob(self, repository: Repository, token: SecretValue, blob: str) -> bytes:
        path = f"/repos/{repository.full_name}/git/blobs/{quote(blob)}"
        content = self._get(token, path, RAW)
        if blob_id(content) != blob:
            raise VendorFailed("GitHub's blob isn't the one asked")
        return content

    def _archive(self, repository: Repository, token: SecretValue, commit: str) -> bytes:
        path = f"/repos/{repository.full_name}/tarball/{commit}"
        try:
            reply = self._sent(token, path, HEADERS)
        except Redirected as redirect:
            # Not swallowed: the redirect is the answer GitHub's contract gives.
            if redirect.status != 302 or redirect.location is None:
                raise VendorFailed("GitHub's redirect isn't one to an archive") from None
            return self._archive_at(redirect.location)
        raise VendorFailed(f"GitHub answered {reply.status}, not 302")

    def _archive_at(self, location: SecretValue) -> bytes:
        """The archive at the address GitHub gave, asked for with no credential of the landlord's.
        The address holds a token of GitHub's, so no reason repeats it."""
        try:
            address = urlsplit(location.reveal())
            query = parse_qsl(address.query, keep_blank_values=True, strict_parsing=True)
        except ValueError:
            # Not swallowed: an address that can't be read is refused, without its text.
            raise VendorFailed("GitHub's address for the archive can't be read") from None
        if (address.scheme, address.netloc) != ("https", ARCHIVE_HOST):
            raise VendorFailed("GitHub's address for the archive isn't on its archive host")
        try:
            reply = self._outbound.send(
                "GET",
                ARCHIVE_HOST,
                address.path,
                query=query,
                headers={"User-Agent": HEADERS["User-Agent"]},
                permit=get_permit_for(ARCHIVE_HOST, address.path),
                credential=None,
                body=None,
                timeout=ARCHIVE_TIMEOUT,
                largest_body=LARGEST_ARCHIVE,
            )
        except (Refused, NoAnswer, ValueError) as error:
            raise VendorFailed(f"GitHub gave no archive: {type(error).__name__}") from None
        if reply.status != 200:
            raise VendorFailed(f"GitHub's archive host answered {reply.status}, not 200")
        return reply.body

    def _get(
        self,
        token: SecretValue,
        path: str,
        headers: dict[str, str],
        *,
        query: tuple[tuple[str, str], ...] = (),
    ) -> bytes:
        try:
            reply = self._sent(token, path, headers, query=query)
        except Redirected:
            raise VendorFailed("GitHub answered with a redirect, not 200") from None
        if reply.status != 200:
            raise VendorFailed(f"GitHub answered {reply.status}, not 200")
        return reply.body

    def _sent(
        self,
        token: SecretValue,
        path: str,
        headers: dict[str, str],
        *,
        query: tuple[tuple[str, str], ...] = (),
    ) -> Reply:
        """GitHub's reply to one GET. A redirect raises `Redirected`, for the caller to judge."""
        try:
            return self._outbound.send(
                "GET",
                GITHUB,
                path,
                query=query,
                headers=headers,
                permit=lambda method, host, asked: (method, host, asked) == ("GET", GITHUB, path),
                credential=token,
                body=None,
                timeout=TIMEOUT,
            )
        except Redirected:
            raise
        except (Refused, NoAnswer, ValueError) as error:
            raise VendorFailed(f"GitHub gave no answer: {type(error).__name__}") from None


def _is_a_file(entry: object) -> bool:
    if not isinstance(entry, dict):
        raise VendorFailed("an entry in GitHub's tree isn't an object")
    return entry.get("type") == "blob"


def _entry(entry: dict) -> tuple[str, TreeEntry]:
    path, mode, blob, size = (entry.get(key) for key in ("path", "mode", "sha", "size"))
    if not is_a_writers_path(path) or not isinstance(path, str):
        raise VendorFailed("a path in GitHub's tree isn't one a launch takes")
    if mode not in FILE_MODES | {SYMLINK_MODE} or not isinstance(blob, str):
        raise VendorFailed("an entry in GitHub's tree isn't a file or a symlink with a blob")
    if type(size) is not int or len(blob) != 40:
        raise VendorFailed("an entry in GitHub's tree has no size or blob id")
    return path, TreeEntry(str(mode), blob)


def commit_tar(
    code: MembersCode, repository: Repository, commit: str, *, into: str = "", under: str = ""
) -> bytes:
    """A tar of the files the commit holds in its folder `under`, the whole commit for ``, each
    put in the folder `into`, the tar's root for ``. Neither has a slash at either end."""
    tree = code.tree(repository, commit)
    contents = code.contents(repository, commit, tree, under=under)
    copied = io.BytesIO()
    with tarfile.open(fileobj=copied, mode="w", format=tarfile.PAX_FORMAT) as tar:
        if into:
            folder = tarfile.TarInfo(into)
            folder.type, folder.mode = tarfile.DIRTYPE, 0o755
            tar.addfile(folder)
        for path, content in sorted(contents.items()):
            name = path.removeprefix(f"{under}/") if under else path
            member = tarfile.TarInfo(f"{into}/{name}" if into else name)
            entry = tree[path]
            if entry.mode == SYMLINK_MODE:
                target = content.decode("utf-8", "surrogateescape")
                member.type, member.linkname = tarfile.SYMTYPE, target
                tar.addfile(member)
            else:
                member.mode, member.size = (
                    (0o755 if entry.mode == "100755" else 0o644),
                    len(content),
                )
                tar.addfile(member, io.BytesIO(content))
    return copied.getvalue()
