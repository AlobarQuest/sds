"""One line of a `.gitignore`, read as git's wildmatch reads it, and matched in time linear in the
pattern and the path.

A pattern is matched one path segment at a time. A `**` segment stands for any number of segments,
and which segments the pattern can have reached is kept as a set, so none is tried twice. Within a
segment, each part between two `*`s is taken at the first place it fits, and never given back: a
part has one length, so a later place can't match where the first doesn't. The regular expression
says so with an atomic group for each part, and so never backtracks across a `*`.

A line that can't be read raises `PatternError`: one longer than `LONGEST_PATTERN`, longer than any
path; one that ends in a lone backslash; or one with a character class that has no end, a range
that runs backwards, or a name POSIX doesn't give. The message never quotes the line.
"""

import re
from dataclasses import dataclass
from typing import Final

LONGEST_PATTERN: Final = 4096
# The characters of each class POSIX names, as the inside of a regular expression's class.
POSIX_CLASSES: Final = {
    "alnum": "0-9A-Za-z",
    "alpha": "A-Za-z",
    "blank": r" \t",
    "cntrl": r"\x00-\x1f\x7f",
    "digit": "0-9",
    "graph": r"\x21-\x7e",
    "lower": "a-z",
    "print": r"\x20-\x7e",
    "punct": r"\x21-\x2f\x3a-\x40\x5b-\x60\x7b-\x7e",
    "space": r"\t-\r ",
    "upper": "A-Z",
    "xdigit": "0-9A-Fa-f",
}
NAMED: Final = re.compile(r"\[:([^]]*):\]")


class PatternError(Exception):
    """A pattern can't be read. The message says why, and never quotes it."""


@dataclass(frozen=True)
class Pattern:
    """A pattern's segments, None for a `**`; whether it's matched from its file's folder, or
    against a name alone; whether it matches a folder only; and whether it takes a path back."""

    segments: tuple[re.Pattern[str] | None, ...]
    anchored: bool
    folders_only: bool
    negated: bool

    def matches(self, names: list[str], *, is_folder: bool) -> bool:
        """Whether it matches the path whose segments below its file's folder are `names`."""
        if self.folders_only and not is_folder:
            return False
        names = names if self.anchored else names[-1:]
        reached = {0}
        for index, segment in enumerate(self.segments):
            if not reached:
                return False
            if segment is not None:
                reached = {
                    at + 1 for at in reached if at < len(names) and segment.fullmatch(names[at])
                }
            elif index == len(self.segments) - 1:
                # A `**` at the end is what's inside a folder, never the folder itself.
                return min(reached) < len(names)
            else:
                reached = set(range(min(reached), len(names) + 1))
        return len(names) in reached


def read_pattern(line: str) -> Pattern | None:
    """The pattern `line` holds, None for a blank one or a comment."""
    line = _without_trailing_spaces(line)
    if not line or line.startswith("#"):
        return None
    if len(line) > LONGEST_PATTERN:
        raise PatternError(f"a pattern is longer than {LONGEST_PATTERN} characters")
    negated = line.startswith("!")
    line = line.removeprefix("!")
    folders_only = line.endswith("/")
    line = line.removesuffix("/")
    if not line:
        return None
    return Pattern(_segments(line.removeprefix("/")), "/" in line, folders_only, negated)


def _without_trailing_spaces(line: str) -> str:
    """`line` without the spaces at its end, but for one a backslash escapes."""
    kept = line.rstrip(" ")
    backslashes = len(kept) - len(kept.rstrip("\\"))
    return kept + " " if len(kept) < len(line) and backslashes % 2 else kept


def _segments(glob: str) -> tuple[re.Pattern[str] | None, ...]:
    """Each segment of `glob`: a `/` ends one, escaped or not, but for one in a character class."""
    segments: list[re.Pattern[str] | None] = []
    # The segment being read: its parts between `*`s, and where it starts.
    parts, start, index = [""], 0, 0
    while index < len(glob):
        character = glob[index]
        if character == "/" or glob.startswith("\\/", index):
            segments.append(_segment(glob[start:index], parts))
            start = index = index + (1 if character == "/" else 2)
            parts = [""]
        elif character == "*":
            parts.append("")
            index += 1
        else:
            piece, index = _one(glob, index)
            parts[-1] += piece
    segments.append(_segment(glob[start:], parts))
    return tuple(segments)


def _segment(glob: str, parts: list[str]) -> re.Pattern[str] | None:
    """The regular expression for one segment, by its parts between `*`s, or None for a `**`."""
    if len(glob) > 1 and not glob.strip("*"):
        return None
    first, *rest = parts
    if not rest:
        return re.compile(first, re.DOTALL)
    *middle, last = rest
    taken = "".join(f"(?>.*?{part})" for part in middle if part)
    return re.compile(f"{first}{taken}.*{last}", re.DOTALL)


def _one(glob: str, index: int) -> tuple[str, int]:
    """The regular expression for what matches one character at `index`, and where it ends."""
    character = glob[index]
    if character == "?":
        return ".", index + 1
    if character == "[":
        return _class(glob, index + 1)
    if character == "\\":
        character, index = _escaped(glob, index)
        return re.escape(character), index
    return re.escape(character), index + 1


def _escaped(glob: str, index: int) -> tuple[str, int]:
    """The character the backslash at `index` escapes, and where it ends."""
    if index + 1 >= len(glob):
        raise PatternError("a pattern ends in a lone backslash")
    return glob[index + 1], index + 2


def _class(glob: str, index: int) -> tuple[str, int]:
    """The character class whose inside starts at `index`, and where it ends. A `]` that comes
    first is one of its characters."""
    negated = glob.startswith(("!", "^"), index)
    index += negated
    inside, first = "", True
    while first or not glob.startswith("]", index):
        first = False
        name = NAMED.match(glob, index)
        if name is None:
            piece, index = _range(glob, index)
        elif name[1] in POSIX_CLASSES:
            piece, index = POSIX_CLASSES[name[1]], name.end()
        else:
            raise PatternError("a pattern's character class has a name POSIX doesn't give")
        inside += piece
    return f"[{'^' if negated else ''}{inside}]", index + 1


def _range(glob: str, index: int) -> tuple[str, int]:
    """The character at `index` in a class, or the range that starts with it, and where it ends."""
    low, index = _in_class(glob, index)
    if not glob.startswith("-", index) or glob.startswith("-]", index):
        return re.escape(low), index
    high, index = _in_class(glob, index + 1)
    if low > high:
        raise PatternError("a pattern's character class has a range that runs backwards")
    return f"{re.escape(low)}-{re.escape(high)}", index


def _in_class(glob: str, index: int) -> tuple[str, int]:
    if index >= len(glob):
        raise PatternError("a pattern's character class has no end")
    return _escaped(glob, index) if glob[index] == "\\" else (glob[index], index + 1)
