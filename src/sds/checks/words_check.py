"""Check that no file uses a word the model lists as one not to use.

A file is examined as text, whatever its kind, so identifiers, comments, docstrings, strings, and
documents are all read in the same way.
"""

from dataclasses import dataclass, field
from pathlib import Path

from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tree import files_in, text_of
from sds.checks.word_exceptions import (
    EXCEPTIONS,
    AssignedName,
    WordException,
    is_a_declaration,
    read_assigned_names,
    read_exceptions,
)
from sds.checks.word_list import LIST, Word, read_list
from sds.checks.word_matches import Match, find_words

# The list holds every listed word. uv writes the lock file from other projects' names. The reports
# are the workshop's dated records, which aren't rewritten.
LEFT_OUT = (LIST, Path("uv.lock"), Path("docs/superpowers/reports"))


@dataclass
class _Search:
    words: tuple[Word, ...]
    entries: list[WordException]
    names: list[AssignedName]
    used: set[int] = field(default_factory=set)
    used_names: set[int] = field(default_factory=set)
    problems: list[str] = field(default_factory=list)

    def examine(self, path: Path, text: str, *, is_name: bool = False) -> None:
        for match in find_words(text, self.words):
            if not self._is_excused(path, text, match, is_name):
                line = text.count("\n", 0, match.start) + 1
                place = f"the name {path}" if is_name else f"{path}:{line}"
                self.problems.append(f"{place} says {_advice(match.word)}")

    def _is_excused(self, path: Path, text: str, match: Match, is_name: bool) -> bool:
        if is_name:
            return self._is_excused_by_a_phrase(path, text, match)
        if path == EXCEPTIONS and is_a_declaration([*self.entries, *self.names], text, match):
            return True
        for number, name in enumerate(self.names):
            if name.covers(path) and name.excuses(text, match):
                self.used_names.add(number)
                return True
        return self._is_excused_by_a_phrase(path, text, match)

    def _is_excused_by_a_phrase(self, path: Path, text: str, match: Match) -> bool:
        for number, entry in enumerate(self.entries):
            if entry.file != path.as_posix() or self.is_bare(entry):
                continue
            if entry.excuses(text, match):
                self.used.add(number)
                return True
        return False

    def is_bare(self, entry: WordException) -> bool:
        """A phrase with nothing but listed words in it covers every use in its file."""
        listed = {
            place
            for match in find_words(entry.phrase, self.words)
            for place in range(match.start, match.end)
        }
        rest = [c for place, c in enumerate(entry.phrase) if place not in listed]
        return not any(character.isalnum() for character in rest)

    def dead_exceptions(self, unread: set[str]) -> list[str]:
        problems = []
        for number, entry in enumerate(self.entries):
            if self.is_bare(entry):
                reason = "has to hold more than the word"
            elif number in self.used or entry.file in unread:
                continue
            else:
                reason = "excuses nothing"
            problems.append(f"the exception for {entry.file} {reason}: {entry.phrase!r}")
        for number, name in enumerate(self.names):
            if number in self.used_names or any(_folder(file) == name.folder for file in unread):
                continue
            place = f"the name {name.name} in {name.folder}"
            problems.append(f"the exception for {place} excuses nothing")
        return problems


def check_words(root: Path) -> Found:
    search = _Search(read_list(root).words, read_exceptions(root), read_assigned_names(root))
    paths = [path for path in files_in(root) if not _is_left_out(path)]
    for path in sorted(_names(paths)):
        search.examine(path, path.name, is_name=True)
    unchecked: dict[str, str] = {}
    for path in paths:
        try:
            search.examine(path, text_of(root, path))
        except CouldntCheckError as error:
            unchecked[path.as_posix()] = str(error)
    problems = search.problems + search.dead_exceptions(set(unchecked))
    # The exceptions list is always there, so it isn't evidence that anything was examined.
    count = len(set(paths) - {EXCEPTIONS}) - len(unchecked)
    return Found(count, "files", tuple(problems), tuple(unchecked.values()))


def _is_left_out(path: Path) -> bool:
    return any(path.is_relative_to(left_out) for left_out in LEFT_OUT)


def _folder(file: str) -> str:
    return Path(file).parent.as_posix()


def _names(paths: list[Path]) -> set[Path]:
    """Every file, and every directory that holds one."""
    return {name for path in paths for name in (path, *path.parents)} - {Path(".")}


def _advice(word: Word) -> str:
    sense = f" ({word.sense})" if word.sense else ""
    return f'"{word.word}"{sense}; use: {word.use}'
