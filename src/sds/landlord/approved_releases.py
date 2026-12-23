"""The list of approved releases as the landlord reads it, and how many merges came after the newest
one: both from the public repository, over the outbound guard, with no credential. An image can't
hold its own digest, so the list can't be in the landlord's.

- The list is at `ListAddress`, a file on one branch at GitHub's host for raw files. A reply is
  taken only when it's a `200` of at most `LARGEST_LIST` bytes and of the list's shape
  (`release_list`), with at least one release.
- The merges are the branch's own commits after the newest release's, by GitHub's list of commits
  (`GET /repos/{owner}/{name}/commits`, a page at a time), followed from the branch's head by each
  one's first parent until the release's. One that changes the list's file alone is left out: a
  commit GitHub gives for that path, whose own reply (`GET .../commits/{sha}`) names that one file.

Each reply is checked before it's used (rule 30). Anything else raises `VendorFailed`, whose reason
never holds GitHub's text.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from sds.checks.json_object import list_from, object_from
from sds.checks.release_list import LARGEST_LIST, Release, ReleaseListError, releases_from
from sds.checks.word_list import COMMIT
from sds.identity_and_secrets.address_characters import HTTPS_SCHEME
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused, get_permit_for
from sds.landlord.github_app import GITHUB, HEADERS
from sds.landlord.vendors import VendorFailed

RAW_HOST: Final = "raw.githubusercontent.com"
TIMEOUT: Final = 30.0
A_PAGE: Final = 100
# The most pages of commits read for one count, well inside what GitHub allows with no credential.
MOST_PAGES: Final = 10
_SEGMENT: Final = r"[A-Za-z0-9_-][A-Za-z0-9._-]*"
ADDRESS: Final = re.compile(
    rf"{HTTPS_SCHEME}{re.escape(RAW_HOST)}/(?P<repository>{_SEGMENT}/{_SEGMENT})"
    rf"/(?P<branch>{_SEGMENT})/(?P<file>{_SEGMENT}(?:/{_SEGMENT})*)"
)


@dataclass(frozen=True)
class ListAddress:
    """Where the list is: a repository as `owner/name`, its branch, and the file's path there."""

    repository: str
    branch: str
    file: str


def list_address(given: str) -> ListAddress | None:
    """The address `given` is, or None when it isn't one of a file on GitHub's host for them."""
    found = ADDRESS.fullmatch(given)
    return None if found is None else ListAddress(**found.groupdict())


class ApprovedReleases:
    def __init__(self, address: ListAddress, outbound: Outbound) -> None:
        self._address = address
        self._outbound = outbound

    def read(self) -> tuple[Release, ...]:
        """Every approved release, oldest first: at least one, or `VendorFailed`."""
        at = self._address
        path = f"/{at.repository}/{at.branch}/{at.file}"
        given = self._get(RAW_HOST, path, "the list of approved releases", most=LARGEST_LIST)
        try:
            releases = releases_from(given)
        except ReleaseListError as error:
            raise VendorFailed(f"the list of approved releases can't be used: {error}") from None
        if not releases:
            raise VendorFailed("the list of approved releases has no entry")
        return releases

    def waiting(self, commit: str) -> int:
        """How many merges the branch has after `commit`, those that change the list alone left
        out, or `VendorFailed`."""
        after = self._after(commit)
        at_the_list = self._commits(1, (("path", self._address.file),))
        return len(after) - sum(self._is_the_lists(each) for each in at_the_list if each in after)

    def _after(self, commit: str) -> set[str]:
        """The branch's own commits after `commit`."""
        parents: dict[str, str | None] = {}
        after: set[str] = set()
        at: str | None = None
        for page in range(1, MOST_PAGES + 1):
            found = self._commits(page)
            at = at or next(iter(found), None)
            parents |= found
            # One seen before is a circle, which leads nowhere.
            while at in parents and at != commit and at not in after:
                after.add(at)
                at = parents[at]
            if at == commit:
                return after
            if at is None or len(found) < A_PAGE:
                break
        raise VendorFailed("GitHub's commits don't lead to the approved release's")

    def _commits(self, page: int, more: Sequence[tuple[str, str]] = ()) -> dict[str, str | None]:
        """One page of the branch's commits, newest first, each with its first parent."""
        asked = (("sha", self._address.branch), ("per_page", str(A_PAGE)), ("page", str(page)))
        path = f"/repos/{self._address.repository}/commits"
        given = list_from(self._get(GITHUB, path, "GitHub's commits", query=(*asked, *more)))
        if given is None or len(given) > A_PAGE:
            raise VendorFailed("GitHub's commits aren't one page of a list")
        return dict(_commit(each) for each in given)

    def _is_the_lists(self, commit: str) -> bool:
        """Whether `commit` changes the list's file and no other."""
        path = f"/repos/{self._address.repository}/commits/{commit}"
        given = object_from(self._get(GITHUB, path, "GitHub's commit")) or {}
        files = given.get("files")
        if given.get("sha") != commit or not isinstance(files, list):
            raise VendorFailed("GitHub's commit doesn't give its files")
        names = [each.get("filename") if isinstance(each, dict) else None for each in files]
        return names == [self._address.file]

    def _get(
        self,
        host: str,
        path: str,
        what: str,
        *,
        query: Sequence[tuple[str, str]] = (),
        most: int | None = None,
    ) -> bytes:
        try:
            reply = self._outbound.send(
                "GET",
                host,
                path,
                query=query,
                headers=HEADERS if host == GITHUB else {"User-Agent": HEADERS["User-Agent"]},
                permit=get_permit_for(host, path),
                credential=None,
                body=None,
                timeout=TIMEOUT,
                largest_body=most,
            )
        except (Refused, NoAnswer, ValueError) as error:
            # A `NoAnswer` says a status or an error's type, never what was sent or received.
            why = str(error) if isinstance(error, NoAnswer) else type(error).__name__
            raise VendorFailed(f"{what} couldn't be read: {why}") from None
        if reply.status != 200:
            raise VendorFailed(f"{what} couldn't be read: the answer was {reply.status}, not 200")
        return reply.body


def _commit(given: object) -> tuple[str, str | None]:
    """A commit's id and its first parent's, None for one with no parent."""
    commit = given if isinstance(given, dict) else {}
    parents = commit.get("parents")
    if not isinstance(parents, list):
        raise VendorFailed("GitHub's commits hold one with no list of parents")
    first = parents[0].get("sha") if parents and isinstance(parents[0], dict) else None
    ids = (commit.get("sha"), *([first] if parents else []))
    if not all(isinstance(each, str) and COMMIT.fullmatch(each) for each in ids):
        raise VendorFailed("GitHub's commits hold one with no full commit id")
    return str(ids[0]), first
