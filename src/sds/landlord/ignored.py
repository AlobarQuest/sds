"""Which of a launch's untracked paths git ignores, by the `.gitignore` files the launch holds, so
the read-out compares as git compares a working tree with its commit (`landlord_launch_read`). A
tracked path is never ignored; the caller asks only about paths the commit doesn't hold.

Each `.gitignore` applies to its own folder and below, a deeper one's patterns after a shallower
one's, and the last pattern that matches decides. A pattern holding a `/` before its end is
anchored to its file's folder; otherwise it matches a name at any depth. A trailing `/` matches a
folder only, a leading `!` takes a path back, and `*`, `?`, `[...]`, and `**` match as git's do
(`ignore_pattern`). A path under an ignored folder is ignored, whatever a later pattern says, as in
git, so a `.gitignore` in an ignored folder is never read.

The launch writes these files, so what they can cost is bounded: each match takes time linear in
the pattern and the path, at most `MOST_PATTERNS` patterns are read, and `check_time`, called before
each pattern is read or matched, raises once the read-out is past its time limit. A pattern that
can't be read, or one past the most, raises `VendorFailed`, whose reason never quotes the file.
"""

from collections.abc import Callable, Mapping
from typing import Final

from sds.landlord.ignore_pattern import Pattern, PatternError, read_pattern
from sds.landlord.vendors import VendorFailed

GITIGNORE: Final = ".gitignore"
MOST_PATTERNS: Final = 20_000


class Ignored:
    """Built from each `.gitignore`'s text, by the path of its folder ("" for the root)."""

    def __init__(self, gitignores: Mapping[str, str], check_time: Callable[[], None]) -> None:
        self._gitignores = gitignores
        self._check_time = check_time
        self._patterns: dict[str, list[Pattern]] = {}
        self._patterns_read = 0
        self._folders: dict[str, bool] = {}

    def __call__(self, path: str) -> bool:
        """Whether git ignores the untracked file at `path`."""
        segments = path.split("/")
        for depth in range(1, len(segments)):
            folder = "/".join(segments[:depth])
            if folder not in self._folders:
                self._folders[folder] = self._decided(segments[:depth], is_folder=True)
            if self._folders[folder]:
                return True
        return self._decided(segments, is_folder=False)

    def _decided(self, segments: list[str], *, is_folder: bool) -> bool:
        """What the last pattern that matches says, the deepest `.gitignore`'s last."""
        self._check_time()
        for depth in reversed(range(len(segments))):
            folder = "/".join(segments[:depth])
            if folder not in self._gitignores:
                continue
            for pattern in reversed(self._patterns_of(folder)):
                self._check_time()
                if pattern.matches(segments[depth:], is_folder=is_folder):
                    return not pattern.negated
        return False

    def _patterns_of(self, folder: str) -> list[Pattern]:
        if folder not in self._patterns:
            self._patterns[folder] = self._read(self._gitignores[folder])
        return self._patterns[folder]

    def _read(self, text: str) -> list[Pattern]:
        patterns = []
        for line in text.split("\n"):
            self._check_time()
            try:
                pattern = read_pattern(line.removesuffix("\r"))
            except PatternError as error:
                raise VendorFailed(f"a .gitignore in the launch can't be read: {error}") from None
            if pattern is None:
                continue
            self._patterns_read += 1
            if self._patterns_read > MOST_PATTERNS:
                raise VendorFailed(
                    f"the launch's .gitignore files hold more than {MOST_PATTERNS} patterns"
                )
            patterns.append(pattern)
        return patterns
