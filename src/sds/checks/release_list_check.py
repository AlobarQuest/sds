"""Check the list of approved releases (`release_list`): it's of its shape, and it was only ever
added to.

Each version of the list that a commit put on `main` is compared with the tree's: its entries have
to be the tree's first ones, unchanged. The commits are the first parents' alone, from where this
branch left `origin/main`, so a branch may mend its own entry before it's merged. With no
`origin/main`, they're this branch's. Comments aren't compared.

It's couldn't check when the list isn't there, when the history can't be read whole, or when an
earlier version can't be read.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

from sds.checks.git import confirm_the_repository, git
from sds.checks.release_list import RELEASE_LIST, Release, ReleaseListError, releases_from
from sds.checks.run_check import CouldntCheckError, Found

MAIN: Final = "refs/remotes/origin/main"
THINGS: Final = "versions of the list of approved releases"


def check_release_list(root: Path) -> Found:
    try:
        given = (root / RELEASE_LIST).read_bytes()
    except OSError as error:
        raise CouldntCheckError(f"{RELEASE_LIST} can't be read: {type(error).__name__}") from error
    try:
        releases = releases_from(given)
    except ReleaseListError as error:
        return Found(1, THINGS, tuple(f"{RELEASE_LIST}: {each}" for each in error.problems))
    confirm_the_repository(root)
    if git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == b"true":
        raise CouldntCheckError(
            "the history is shallow, so the list's earlier versions are missing"
        )
    versions = list(_versions(root))
    problems: dict[str, None] = {}
    unchecked = []
    for commit, earlier in versions:
        try:
            before = releases_from(earlier)
        except ReleaseListError as error:
            unchecked.append(f"{RELEASE_LIST} at {commit[:12]} can't be read: {error}")
            continue
        problems |= dict.fromkeys(_changed(before, releases))
    return Found(len(versions) + 1, THINGS, tuple(problems), tuple(unchecked))


def _versions(root: Path) -> Iterator[tuple[str, bytes]]:
    """Each commit that changed the list and still has one, newest first, and its list."""
    mains = git(root, "for-each-ref", "--format=%(objectname)", MAIN).stdout.decode().split()
    start = git(root, "merge-base", "HEAD", *mains).stdout.decode().strip() if mains else "HEAD"
    asked = ("rev-list", "--first-parent", start, "--", str(RELEASE_LIST))
    for commit in git(root, *asked).stdout.decode().split():
        if git(root, "ls-tree", commit, "--", str(RELEASE_LIST)).stdout:
            yield commit, git(root, "show", f"{commit}:{RELEASE_LIST}").stdout


def _changed(before: tuple[Release, ...], now: tuple[Release, ...]) -> list[str]:
    """Each entry of `before` that `now` doesn't hold unchanged, at the same place."""
    return [
        f"{RELEASE_LIST}: entry {number} was changed or taken away; an entry is only ever added"
        for number, entry in enumerate(before, start=1)
        if now[number - 1 : number] != (entry,)
    ]
