"""The one repository a reader reads, what a caller may name in it, and the permit (rule 25).

A caller's value of the wrong shape is refused with `ValueError` before anything is sent. The
permit allows a GET to GitHub's API host, over https, for this repository's paths only. A second
permit allows exactly one GET, of the repository itself, which names its default branch. An
`ExactPermit` names each exact request a write may send, body and all.
"""

import re
from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.outbound import Permit

API_HOST: Final = "api.github.com"
COMMIT: Final = re.compile(r"[0-9a-f]{40}")
# GitHub's shapes: an owner is up to 39 letters, digits, and single hyphens inside; a name is
# up to 100 letters, digits, dots, hyphens, and underscores, and is never `.` or `..`.
OWNER: Final = re.compile(r"[A-Za-z0-9](?:-?[A-Za-z0-9]){0,38}")
NAME: Final = re.compile(r"[A-Za-z0-9._-]{1,100}")
# A branch is segments of these characters, none starting with a dot or holding two in a row.
BRANCH_SEGMENT: Final = re.compile(r"[A-Za-z0-9_+=@-](?:[A-Za-z0-9._+=@-]*[A-Za-z0-9_+=@-])?")
CHECK_NAME: Final = re.compile(r"[^\x00-\x1f\x7f]{1,255}")


@dataclass(frozen=True)
class Repository:
    owner: str
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.owner, str) or OWNER.fullmatch(self.owner) is None:
            raise ValueError("an owner is letters, digits, and single hyphens inside")
        if not isinstance(self.name, str) or NAME.fullmatch(self.name) is None:
            raise ValueError("a repository's name is letters, digits, dots, hyphens, underscores")
        if self.name in {".", ".."}:
            raise ValueError("a repository's name is never a dot segment")

    @property
    def path(self) -> str:
        return f"/repos/{self.owner}/{self.name}"


def permit_for(repository: Repository) -> Permit:
    inside = f"{repository.path}/"

    def permit(method: str, host: str, path: str) -> bool:
        return method == "GET" and host == API_HOST and path.startswith(inside)

    return permit


def permit_for_the_repository(repository: Repository) -> Permit:
    """Allows exactly the read of `repository` itself, which names its default branch."""

    def permit(method: str, host: str, path: str) -> bool:
        return host == API_HOST and (method, path) == ("GET", repository.path)

    return permit


type Request = tuple[str, str, bytes | None]


@dataclass(frozen=True)
class ExactPermit:
    """Each exact request a write may send, by method, path, and body. Called as a `Permit`, with a
    method, a host, and a path, it allows only those; `allows` also judges the body."""

    requests: frozenset[Request]

    def __call__(self, method: str, host: str, path: str) -> bool:
        return host == API_HOST and any((method, path) == named[:2] for named in self.requests)

    def allows(self, method: str, path: str, body: bytes | None) -> bool:
        return (method, path, body) in self.requests


def a_commit(commit: object) -> str:
    if not isinstance(commit, str) or COMMIT.fullmatch(commit) is None:
        raise ValueError("a commit is 40 lowercase hex characters")
    return commit


def a_branch(branch: object) -> str:
    if not isinstance(branch, str) or not all(
        BRANCH_SEGMENT.fullmatch(segment) and ".." not in segment for segment in branch.split("/")
    ):
        raise ValueError("a branch is segments of letters, digits, and . _ + = @ -")
    if branch.startswith("-"):
        raise ValueError("a branch never starts with a hyphen")
    return branch


def a_check_name(name: object) -> str:
    if not isinstance(name, str) or CHECK_NAME.fullmatch(name) is None or name != name.strip():
        raise ValueError("a check's name is text, with no control character or space around it")
    return name


def a_count(count: object, what: str) -> int:
    if type(count) is not int or count < 1:
        raise ValueError(f"{what} is a whole number, 1 or more")
    return count
