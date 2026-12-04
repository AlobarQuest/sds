"""The exceptions to the words check, and the reason for each.

An `[[exception]]` is a phrase in one file. An `[[assigned_name]]` is a name that a line starts by
assigning, in every file directly in one folder.
"""

import json
import re
import tomllib
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from sds.checks.run_check import CouldntCheckError
from sds.checks.tree import text_of
from sds.checks.word_matches import Match

EXCEPTIONS = Path("src/sds/checks/word_exceptions.toml")


@dataclass(frozen=True)
class WordException:
    file: str
    phrase: str
    reason: str

    def excuses(self, text: str, match: Match) -> bool:
        return _is_inside(match, _places(self.phrase, text))


@dataclass(frozen=True)
class AssignedName:
    folder: str
    name: str
    reason: str

    def __post_init__(self) -> None:
        if not self.name.isidentifier():
            raise ValueError("a name is a Python identifier")

    def covers(self, path: Path) -> bool:
        return path.parent.as_posix() == self.folder

    def excuses(self, text: str, match: Match) -> bool:
        # The name starts a line, and one equals sign follows it on that line.
        pattern = rf"^{re.escape(self.name)}(?=[ \t]*=(?!=))"
        return _is_inside(match, (place.span() for place in re.finditer(pattern, text, re.M)))


SHAPES = {"exception": WordException, "assigned_name": AssignedName}


def read_exceptions(root: Path) -> list[WordException]:
    return [entry for entry in _read(root) if isinstance(entry, WordException)]


def read_assigned_names(root: Path) -> list[AssignedName]:
    return [entry for entry in _read(root) if isinstance(entry, AssignedName)]


def _read(root: Path) -> list[WordException | AssignedName]:
    text = text_of(root, EXCEPTIONS)
    try:
        contents = tomllib.loads(text)
        entries = [
            _entry(shape, values)
            for key, shape in SHAPES.items()
            for values in contents.pop(key, [])
        ]
        if contents:
            raise ValueError(f"it holds {sorted(contents)}")
        return entries
    except (ValueError, TypeError) as error:
        raise CouldntCheckError(f"{EXCEPTIONS} isn't a list of exceptions: {error}") from error


def _entry(
    shape: type[WordException | AssignedName], values: dict[str, str]
) -> WordException | AssignedName:
    keys = {field.name for field in fields(shape)}
    if not isinstance(values, dict) or set(values) != keys:
        raise ValueError(f"an entry has {sorted(keys)}, and nothing else")
    for value in values.values():
        if not isinstance(value, str) or not value.strip() or "\n" in value:
            raise ValueError("each value is one line of text")
    return shape(**values)


def is_a_declaration(
    entries: Sequence[WordException | AssignedName], text: str, match: Match
) -> bool:
    """Whether a match in the exceptions list is inside an entry's own value, not its reason."""
    for entry in entries:
        for key, value in asdict(entry).items():
            line = f"{key} = {json.dumps(value, ensure_ascii=False)}"
            places = _places(line, text) if key != "reason" else iter(())
            if _is_inside(match, places):
                return True
    return False


def _is_inside(match: Match, places: Iterator[tuple[int, int]]) -> bool:
    return any(a <= match.start and match.end <= b for a, b in places)


def _places(phrase: str, text: str) -> Iterator[tuple[int, int]]:
    """Where the phrase is, unless it starts or ends inside a word."""
    before = r"(?<!\w)" if re.match(r"\w", phrase) else ""
    after = r"(?!\w)" if re.search(r"\w$", phrase) else ""
    for place in re.finditer(before + re.escape(phrase) + after, text):
        yield place.span()
