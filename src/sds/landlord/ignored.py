"""Which of a launch's untracked paths git ignores, by the `.gitignore` files the launch holds, so
the read-out compares as git compares a working tree with its commit (`landlord_launch_read`). A
tracked path is never ignored; the caller asks only about paths the commit doesn't hold.

Each `.gitignore` applies to its own folder and below, a deeper one's patterns after a shallower
one's, and the last pattern that matches decides. A pattern holding a `/` before its end is
anchored to its file's folder; otherwise it matches a name at any depth. A trailing `/` matches a
folder only, a leading `!` takes a path back, and `*`, `?`, `[...]`, and `**` match as git's do.
A path under an ignored folder is ignored, whatever a later pattern says, as in git.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

GITIGNORE: Final = ".gitignore"


@dataclass(frozen=True)
class _Pattern:
    regex: re.Pattern[str]
    anchored: bool
    folders_only: bool
    negated: bool

    def matches(self, relative: str, is_folder: bool) -> bool:
        if self.folders_only and not is_folder:
            return False
        subject = relative if self.anchored else relative.rsplit("/", 1)[-1]
        return self.regex.fullmatch(subject) is not None


class Ignored:
    """Built from each `.gitignore`'s text, by the path of its folder ("" for the root)."""

    def __init__(self, gitignores: Mapping[str, str]) -> None:
        self._patterns = {folder: _patterns(text) for folder, text in gitignores.items()}

    def __call__(self, path: str) -> bool:
        """Whether git ignores the untracked file at `path`."""
        segments = path.split("/")
        for depth in range(1, len(segments)):
            if self._decided("/".join(segments[:depth]), is_folder=True):
                return True
        return self._decided(path, is_folder=False)

    def _decided(self, path: str, *, is_folder: bool) -> bool:
        ignored = False
        segments = path.split("/")
        for depth in range(len(segments)):
            folder = "/".join(segments[:depth])
            relative = "/".join(segments[depth:])
            for pattern in self._patterns.get(folder, ()):
                if pattern.matches(relative, is_folder):
                    ignored = not pattern.negated
        return ignored


def _patterns(text: str) -> list[_Pattern]:
    return [pattern for line in text.splitlines() if (pattern := _pattern(line)) is not None]


def _pattern(line: str) -> _Pattern | None:
    line = re.sub(r"(?<!\\) +$", "", line)
    if not line or line.startswith("#"):
        return None
    negated = line.startswith("!")
    if negated or line.startswith(("\\!", "\\#")):
        line = line[1:]
    folders_only = line.endswith("/")
    line = line.rstrip("/")
    if not line:
        return None
    anchored = "/" in line
    return _Pattern(re.compile(_regex(line.lstrip("/"))), anchored, folders_only, negated)


def _regex(glob: str) -> str:
    """The regular expression for one pattern's glob, as git's wildmatch reads it."""
    out, index = [], 0
    while index < len(glob):
        if glob.startswith("**/", index) and (index == 0 or glob[index - 1] == "/"):
            out.append("(?:.*/)?")
            index += 3
        elif glob.startswith("/**", index) and index + 3 == len(glob):
            out.append("/.*")
            index += 3
        else:
            piece, index = _one(glob, index)
            out.append(piece)
    return "".join(out)


def _one(glob: str, index: int) -> tuple[str, int]:
    character = glob[index]
    if character == "*":
        return "[^/]*", index + (2 if glob.startswith("**", index) else 1)
    if character == "?":
        return "[^/]", index + 1
    if character == "\\" and index + 1 < len(glob):
        return re.escape(glob[index + 1]), index + 2
    if character == "[":
        end = glob.find("]", index + 2)
        if end != -1:
            inside = glob[index + 1 : end]
            if inside.startswith("!"):
                inside = "^" + inside[1:]
            return "[" + inside.replace("\\", "\\\\") + "]", end + 1
    return re.escape(character), index + 1
