"""Find listed words in text: whole words in any case, their plurals, and parts of identifiers."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from sds.checks.word_list import ARTICLES, Word

LETTERS = re.compile(r"[^\W\d_]+")
# The parts of a run of letters: capitals with a plural s, capitals before a capitalized part, a
# part in lower case with or without its capital, and capitals alone.
PARTS = re.compile(
    r"[A-Z]{2,}s(?![a-z])|[A-Z]+(?=[A-Z][a-z])|[A-Z]?[^\WA-Z\d_]+|[A-Z]+",
)
# The letters of an escape, such as a newline's, aren't part of the word that follows it.
ESCAPE = re.compile(r"\\(?:x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|[A-Za-z])")


@dataclass(frozen=True)
class Match:
    start: int
    end: int
    word: Word


@dataclass(frozen=True)
class _Token:
    start: int
    end: int
    text: str


def find_words(text: str, words: Sequence[Word]) -> list[Match]:
    """Every listed word in the text. One inside another, longer one isn't named as well."""
    matches = set(_find(text, words))
    matches |= set(_find(ESCAPE.sub(lambda escape: " " * len(escape[0]), text), words))
    longest: list[Match] = []
    for match in sorted(matches, key=lambda match: (match.start, -match.end)):
        if not longest or match.end > longest[-1].end:
            longest.append(match)
    return longest


def _find(text: str, words: Sequence[Word]) -> Iterator[Match]:
    runs = [_Token(*run.span(), run[0].lower()) for run in LETTERS.finditer(text)]
    parts = [
        _Token(run.start + part.start(), run.start + part.end(), part[0].lower())
        for run in runs
        for part in PARTS.finditer(text[run.start : run.end])
        if part[0].lower() not in ARTICLES
    ]
    for word in words:
        wanted = "".join(word.parts)
        forms = (wanted, _plural(wanted))
        # A run is also compared whole, for a word in mixed case. One part can be a whole phrase
        # with nothing between its words.
        for size, tokens in ((1, runs), (1, parts), (len(word.parts), parts)):
            for number in range(len(tokens) - size + 1):
                group = tokens[number : number + size]
                if "".join(token.text for token in group) in forms:
                    yield Match(group[0].start, group[-1].end, word)


def _plural(word: str) -> str:
    if re.search(r"[^aeiou]y$", word):
        return f"{word[:-1]}ies"
    if re.search(r"(?:s|x|z|ch|sh)$", word):
        return f"{word}es"
    return f"{word}s"
