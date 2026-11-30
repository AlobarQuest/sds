"""The exceptions to the words check. Each one is a phrase in one file, and the reason for it."""

import json
import re
import tomllib
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

from sds.checks.run_check import CouldntCheckError
from sds.checks.tree import text_of
from sds.checks.word_matches import Match

EXCEPTIONS = Path("src/sds/checks/word_exceptions.toml")
KEYS = {"file", "phrase", "reason"}


@dataclass(frozen=True)
class WordException:
    file: str
    phrase: str
    reason: str

    def excuses(self, text: str, match: Match) -> bool:
        return any(a <= match.start and match.end <= b for a, b in _places(self.phrase, text))


def read_exceptions(root: Path) -> list[WordException]:
    text = text_of(root, EXCEPTIONS)
    try:
        contents = tomllib.loads(text)
        entries = contents.pop("exception", [])
        if contents:
            raise ValueError(f"it holds {sorted(contents)}")
        return [_entry(values) for values in entries]
    except (ValueError, TypeError) as error:
        raise CouldntCheckError(f"{EXCEPTIONS} isn't a list of exceptions: {error}") from error


def _entry(values: dict[str, str]) -> WordException:
    if not isinstance(values, dict) or set(values) != KEYS:
        raise ValueError(f"an entry has {sorted(KEYS)}, and nothing else")
    for value in values.values():
        if not isinstance(value, str) or not value.strip() or "\n" in value:
            raise ValueError("each value is one line of text")
    return WordException(**values)


def is_a_declaration(entries: list[WordException], text: str, match: Match) -> bool:
    """Whether a match in the exceptions list is inside an entry's own file or phrase."""
    for entry in entries:
        for key, value in asdict(entry).items():
            line = f"{key} = {json.dumps(value, ensure_ascii=False)}"
            places = _places(line, text) if key != "reason" else iter(())
            if any(a <= match.start and match.end <= b for a, b in places):
                return True
    return False


def _places(phrase: str, text: str) -> Iterator[tuple[int, int]]:
    """Where the phrase is, unless it starts or ends inside a word."""
    before = r"(?<!\w)" if re.match(r"\w", phrase) else ""
    after = r"(?!\w)" if re.search(r"\w$", phrase) else ""
    for place in re.finditer(before + re.escape(phrase) + after, text):
        yield place.span()
