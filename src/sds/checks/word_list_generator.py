"""Write the list of words from the model: `python -m sds.checks.word_list_generator <model>`."""

import hashlib
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from sds.checks.word_list import LIST, Word, WordList, find_problem, render

TITLE = "Don't use these words:"
HEADER = ["Word", "Use this"]
RULE = re.compile(r":?-+:?")
# A word or a phrase, and the one sense it's listed in, if it has one.
NAMED = re.compile(r"(?P<word>[^()]+?)(?: \((?P<sense>[^(),]+)\))?")


class ModelError(Exception):
    """The model can't be read as a list of words. The message is the reason."""


def main(arguments: Sequence[str]) -> None:
    if len(arguments) != 1:
        raise ModelError("give the path of the model's file, and nothing else")
    path = Path(arguments[0]).resolve()
    try:
        model = path.read_bytes()
        text = model.decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ModelError(f"the model can't be read: {error}") from error
    commit = _commit(path, model)
    digest = hashlib.sha256(model).hexdigest()
    LIST.write_text(render(WordList(digest, commit, read_table(text))))


def _commit(path: Path, model: bytes) -> str:
    """The commit that last changed the model, which has to hold exactly what was read."""
    commit = _git(path, "log", "-1", "--format=%H", "--", path.name).decode().strip()
    if not commit:
        raise ModelError(f"no commit holds {path.name}")
    if _git(path, "show", f"{commit}:./{path.name}") != model:
        raise ModelError(f"{path.name} differs from its commit, {commit}")
    return commit


def _git(path: Path, *arguments: str) -> bytes:
    command = ["git", "-C", str(path.parent), *arguments]
    done = subprocess.run(command, capture_output=True, timeout=60)
    if done.returncode != 0:
        reason = done.stderr.decode(errors="replace").strip()
        raise ModelError(f"git can't read the model's commit: {reason}")
    return done.stdout


def read_table(model: str) -> tuple[Word, ...]:
    words: list[Word] = []
    for line in _rows(model):
        listed, use = _columns(line)
        words += [_word(name.strip(), use) for name in listed.split(",")]
    if not words:
        raise ModelError("the table has no rows")
    if problem := find_problem(tuple(words)):
        raise ModelError(f"the table {problem}")
    return tuple(words)


def _rows(model: str) -> list[str]:
    lines = [line.strip() for line in model.splitlines()]
    if lines.count(TITLE) != 1:
        raise ModelError(f"the model says {TITLE!r} {lines.count(TITLE)} times, not once")
    after = lines[lines.index(TITLE) + 1 :]
    headings = [number for number, line in enumerate(after) if line.startswith("#")]
    section = after[: headings[0]] if headings else after
    # A row cut off by a blank line, or with no leading bar, still counts as a row.
    table = [line for line in section if "|" in line]
    if len(table) < 2 or _columns(table[0]) != HEADER:
        raise ModelError(f"no table with the columns {HEADER} follows {TITLE!r}")
    if not all(RULE.fullmatch(column) for column in _columns(table[1])):
        raise ModelError("the table's second line isn't its rule")
    start = section.index(table[0])
    if section[start : start + len(table)] != table:
        raise ModelError("the table is in more than one piece")
    return table[2:]


def _columns(line: str) -> list[str]:
    columns = [column.strip() for column in line.split("|")]
    if len(columns) != 4 or columns[0] or columns[3] or "\\" in line:
        raise ModelError(f"this line isn't a row of two columns: {line}")
    return columns[1:3]


def _word(name: str, use: str) -> Word:
    match = NAMED.fullmatch(name)
    if not match:
        raise ModelError(f"{name!r} isn't a word or a phrase")
    return Word(match["word"], match["sense"] or "", use)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except ModelError as error:
        sys.exit(str(error))
