"""Check, inside a built image and as its own user, that the user can't write the installed code
(rule 3). It isn't one of `make check`'s: the `Images` workflow runs it in each image it builds.

It looks at every file and folder of `CODE`, where the image installs its code, SDS's and Python's
and the tools' it calls, and at each folder above them, since who can write a folder can put another
in its place. One the user can write fails, and so does a user that's root, who can write them all.
One the user owns fails whatever its mode, since its owner can change that. A link is judged by what
it leads to and the folders above that; what a folder outside `CODE` holds isn't looked at.

It's couldn't check when one of `CODE` isn't there, when a folder can't be listed, or when the file
system is read-only: that hides what would be writable without it.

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
    # Anything else a link leads to, such as `/dev/null`, holds no code.
    if not (path.is_file() or path.is_dir()):
        return False
    reached = (path, *path.resolve().parents) if path.is_symlink() else (path,)
    return any(each.stat().st_uid == user or os.access(each, os.W_OK) for each in reached)


def _held_in(places: tuple[Path, ...]) -> Iterator[Path]:
    """Each place, all it holds, and each folder above one."""
    for place in places:
        if not place.is_dir():
            raise CouldntCheckError(f"{place} isn't a folder of the image")
        if os.statvfs(place).f_flag & os.ST_RDONLY:
            raise CouldntCheckError(f"{place} is on a read-only file system")
    yield from sorted({above for place in places for above in place.parents})
    for place in places:
        yield place
        for folder, folders, files in os.walk(place, onerror=_raise):
            yield from (Path(folder) / name for name in (*folders, *files))


def _raise(error: OSError) -> None:
    """os.walk skips a folder it can't list unless it's told otherwise."""
    raise CouldntCheckError(f"{error.filename} can't be listed: {type(error).__name__}") from error


def main() -> int:
    result = run_check(NAME, lambda: check_image_code(CODE, os.geteuid()))
    print(result, flush=True)
    return EXIT_CODES[result.answer]


if __name__ == "__main__":
    sys.exit(main())
