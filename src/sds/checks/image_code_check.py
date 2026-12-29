"""Check, inside a built image and as its own user, that the user can't write the installed code
(rule 3). It isn't one of `make check`'s: the `Images` workflow runs it in each image it builds.

It looks at every file and folder of `CODE`, where the image installs its code, SDS's and Python's
and the tools' it calls, and at each folder above them, since who can write a folder can put another
in its place. One the user can write fails, and so does a user that's root, who can write them all.
One the user owns fails whatever its mode, since its owner can change that. A link is judged by what
it leads to and by each folder passed on the way there, and a folder it leads to is looked at like
one of `CODE`.

It's couldn't check when one of `CODE` isn't there, when a folder the user can enter can't be
listed, or when the file system is read-only: that hides what would be writable without it. A folder
that's closed to the user holds nothing the user can write.

It exits 0 for passed, 1 for failed, and 3 for couldn't check, and only passed is green.
"""

import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from sds.checks.result import Answer
from sds.checks.run_check import CouldntCheckError, Found, run_check

NAME: Final = "the image's code"
CODE: Final = (Path("/app"), Path("/opt"), Path("/usr"))
MOST_NAMED: Final = 10
# As many links as Linux follows for one path.
MOST_LINKS: Final = 40
EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}


def check_image_code(places: tuple[Path, ...], user: int) -> Found:
    if user == 0:
        return Found(1, "users", ("the image runs as root, who can write everything",))
    looked = 0
    writable: list[str] = []
    for path in _held_in(places):
        looked += 1
        if _can_write(path, user):
            writable.append(f"{path} can be written by the image's user")
    more = len(writable) - MOST_NAMED
    named = writable[:MOST_NAMED] + ([f"and {more} more"] if more > 0 else [])
    return Found(looked, "files and folders", tuple(named))


def _can_write(path: Path, user: int) -> bool:
    reached = _folders_passed(path) if path.is_symlink() else set[Path]()
    # Anything else a link leads to, such as `/dev/null`, holds no code.
    if path.is_file() or path.is_dir():
        reached.add(path)
    return any(each.stat().st_uid == user or os.access(each, os.W_OK) for each in reached)


def _folders_passed(link: Path) -> set[Path]:
    """Each folder that's looked in to follow `link`, through each link on the way, as far as there
    is one: who can write any of them can change what `link` leads to."""
    passed: set[Path] = set()
    at, left, links = Path("/"), [*reversed(link.parts[1:])], 0
    while left and at.is_dir():
        passed.add(at)
        name = left.pop()
        if name == "..":
            at = at.parent
        elif (at / name).is_symlink():
            links += 1
            if links > MOST_LINKS:
                raise CouldntCheckError(f"{link} leads through too many links")
            to = (at / name).readlink()
            left += reversed(to.parts[1:] if to.is_absolute() else to.parts)
            at = Path("/") if to.is_absolute() else at
        else:
            at /= name
    return passed


def _held_in(places: tuple[Path, ...]) -> Iterator[Path]:
    """Each place, all it holds, each folder above one, and all that a folder a link leads to
    holds."""
    for place in places:
        if not place.is_dir():
            raise CouldntCheckError(f"{place} isn't a folder of the image")
        if os.statvfs(place).f_flag & os.ST_RDONLY:
            raise CouldntCheckError(f"{place} is on a read-only file system")
    yield from sorted({above for place in places for above in place.parents})
    yield from places
    tops = [*places]
    # It grows as links lead to folders outside those it holds.
    for top in tops:
        for folder, folders, files in os.walk(top, onerror=_not_listed):
            for path in (Path(folder) / name for name in (*folders, *files)):
                yield path
                if path.is_symlink() and path.is_dir():
                    target = path.resolve()
                    if not any(target.is_relative_to(each) for each in tops):
                        tops.append(target)


def _not_listed(error: OSError) -> None:
    """os.walk skips a folder it can't list unless it's told otherwise."""
    if isinstance(error, PermissionError) and not os.access(error.filename, os.X_OK):
        # Not swallowed: the user can't reach anything in it, and whose it is was looked at.
        return
    raise CouldntCheckError(f"{error.filename} can't be listed: {type(error).__name__}") from error


def main() -> int:
    result = run_check(NAME, lambda: check_image_code(CODE, os.geteuid()))
    print(result, flush=True)
    return EXIT_CODES[result.answer]


if __name__ == "__main__":
    sys.exit(main())
