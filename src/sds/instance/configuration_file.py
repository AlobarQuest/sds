"""What a configuration file holds, one line's name and value at a time.

`tomllib` stops at the first name that's in a whole file twice, and doesn't say which name it is. A
flat file can be read a statement at a time, so each setting that's there twice is named. A refusal
never holds a parser's own message, which can repeat what the file holds.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Statement:
    line: int
    name: str
    value: object


@dataclass(frozen=True)
class Unparsed:
    """A line that nothing is read from. `name` is what's before its first equals sign."""

    line: int
    name: str


@dataclass(frozen=True)
class Contents:
    statements: tuple[Statement, ...] = ()
    unparsed: Unparsed | None = None
    unread: str = ""


def read_contents(path: Path) -> Contents:
    """`unread` says why no text was read. Nothing after an `unparsed` line is read."""
    try:
        if not path.exists():
            return Contents(unread="is missing")
        # A pipe can be opened and never end.
        if not path.is_file():
            return Contents(unread="isn't a file")
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return Contents(unread="isn't UTF-8 text")
    except (OSError, ValueError) as error:
        return Contents(unread=f"can't be read: {type(error).__name__}")
    return _parse(text)


def _parse(text: str) -> Contents:
    statements: list[Statement] = []
    start, waiting = 1, ""
    for number, line in enumerate(text.split("\n"), start=1):
        waiting += f"{line}\n"
        found = _parsed(waiting)
        if found is None:
            # A value can go on over more lines.
            continue
        statements += [Statement(start, name, value) for name, value in found.items()]
        start, waiting = number + 1, ""
    if not waiting:
        return Contents(tuple(statements))
    name = waiting.partition("=")[0].strip()
    return Contents(tuple(statements), Unparsed(start, name))


def _parsed(text: str) -> dict[str, object] | None:
    try:
        return tomllib.loads(text)
    except (ValueError, RecursionError):
        # RecursionError is from lists inside lists. Both are reported as an unparsed line.
        return None
