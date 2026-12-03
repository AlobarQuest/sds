"""Check that the tree's own `.gitignore` files ignore each pattern of secret files.

For each pattern, git is asked about a path it names at the root and in two folders, so a pattern
anchored to the root alone fails, and so does a rule for one folder. Git also reads
`.git/info/exclude` and the person's excludes files, which don't travel with the repository: a path
counts as ignored only when the pattern that decides it is in a `.gitignore` in the tree, and
doesn't un-ignore it with `!`. A finding names the pattern and the paths that aren't ignored.

The probes can't find every negation, such as `!production.env`, so each of the tree's `.gitignore`
files is read too. A negation is a finding when some name matches both its last path part and a
pattern. The finding names the pattern, the file, and the line, not the line's text.
"""

import glob
import os
import re
from fnmatch import fnmatchcase
from pathlib import Path

from sds.checks.git import confirm_the_repository, git
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.secret_files import SECRET_FILES

THINGS = "patterns of secret files"
IGNORE_FILE = ".gitignore"
PROBE_NAME = "x"
# The second folder's name doesn't start with the first's, so one rule such as `x*/` can't cover
# both, and no pattern of secret files names it.
PROBE_FOLDERS = ("x", "sds-probe")
# git drops a line's trailing spaces unless a backslash escapes them.
TRAILING_SPACES = re.compile(r"(?<!\\) +$")
# A glob is read as tokens: this one for `*`, and a one-character glob for each other character.
ANY_RUN = "*"
# A record of `check-ignore --verbose -z` is the source, its line, the pattern, and the path.
FIELDS = 4


def check_secret_files_ignored(root: Path) -> Found:
    root = root.resolve()
    probes = {pattern: _probes(pattern) for pattern in SECRET_FILES}
    try:
        confirm_the_repository(root)
        ignored = _ignored(root, [path for paths in probes.values() for path in paths])
        ignore_files = _ignore_files(root)
    except CouldntCheckError as error:
        raise CouldntCheckError(f"no pattern of secret files was examined: {error}") from error
    problems = []
    for pattern, paths in probes.items():
        missed = [path for path in paths if path not in ignored]
        if missed:
            problems.append(f"{pattern} isn't ignored: {', '.join(missed)}")
    unread = []
    for ignore_file in ignore_files:
        try:
            text = (root / ignore_file).read_bytes().decode("utf-8", "surrogateescape")
        except OSError as error:
            unread.append(f"{ignore_file} can't be read: {error.strerror}")
            continue
        problems.extend(_negations(ignore_file, text))
    return Found(len(probes), THINGS, tuple(problems), tuple(unread))


def _probes(pattern: str) -> tuple[str, ...]:
    name = pattern.replace("*", PROBE_NAME)
    return name, *(f"{folder}/{name}" for folder in PROBE_FOLDERS)


def _ignore_files(root: Path) -> list[str]:
    """The tree's `.gitignore` files: tracked, and untracked outside an ignored folder."""
    arguments = ("--cached", "--others", "--exclude-standard", "-z")
    output = git(root, "ls-files", *arguments, "--", f":(glob)**/{IGNORE_FILE}").stdout
    paths = [os.fsdecode(path) for path in output.split(b"\0")[:-1]]
    # A file with unmerged changes is listed once for each version.
    return sorted({path for path in paths if Path(path).name == IGNORE_FILE})


def _negations(ignore_file: str, text: str) -> list[str]:
    found = []
    for number, line in enumerate(text.removeprefix("\ufeff").split("\n"), start=1):
        line = TRAILING_SPACES.sub("", line.removesuffix("\r"))
        if not line.startswith("!"):
            continue
        # A negation ending in / names only folders, and a file in one is still ignored. Its last
        # part is empty, which matches no pattern. Case is folded, as git folds it where
        # `core.ignoreCase` is set, so the answer is the same on every machine.
        name = _tokens(line[1:].rsplit("/", 1)[-1].lower())
        for pattern in SECRET_FILES:
            if _overlap(name, _tokens(pattern.lower())):
                found.append(f"{pattern} is un-ignored at {ignore_file} line {number}")
    return found


def _tokens(pattern: str) -> tuple[str, ...]:
    """A glob's tokens, as git reads them: `\\c` is `c`, and a `[` that isn't closed is itself.

    A bracket that holds a class such as `[:lower:]` is read as any one character.
    """
    tokens: list[str] = []
    at = 0
    while at < len(pattern):
        if pattern[at] == "\\" and at + 1 < len(pattern):
            tokens.append(glob.escape(pattern[at + 1]))
            at += 2
            continue
        start = at + 2 if pattern[at + 1 : at + 2] in ("!", "^") else at + 1
        end = pattern.find("]", start + 1) if pattern[at] == "[" else -1
        while end != -1 and pattern[end - 1] == ":" and "[:" in pattern[start:end]:
            end = pattern.find("]", end + 1)
        if end != -1:
            members = pattern[start:end]
            negated = "!" if start == at + 2 else ""
            tokens.append("?" if "[:" in members else f"[{negated}{members}]")
            at = end + 1
        elif pattern[at] == ANY_RUN:
            if tokens[-1:] != [ANY_RUN]:
                tokens.append(ANY_RUN)
            at += 1
        else:
            tokens.append("?" if pattern[at] == "?" else glob.escape(pattern[at]))
            at += 1
    return tuple(tokens)


def _overlap(first: tuple[str, ...], second: tuple[str, ...]) -> bool:
    """Whether some name matches both globs."""
    # can[i][j]: some name matches both first[i:] and second[j:]. Filled from the ends, so a long
    # line needs no deep recursion.
    can = [[False] * (len(second) + 1) for _ in range(len(first) + 1)]
    for i in reversed(range(len(first) + 1)):
        for j in reversed(range(len(second) + 1)):
            if i < len(first) and first[i] == ANY_RUN:
                can[i][j] = can[i + 1][j] or (j < len(second) and can[i][j + 1])
            elif j < len(second) and second[j] == ANY_RUN:
                can[i][j] = can[i][j + 1] or (i < len(first) and can[i + 1][j])
            elif i == len(first) or j == len(second):
                can[i][j] = i == len(first) and j == len(second)
            else:
                can[i][j] = _fits_both(first[i], second[j]) and can[i + 1][j + 1]
    return can[0][0]


def _fits_both(first: str, second: str) -> bool:
    """Whether a character fits two one-character globs.

    Only the characters they name are tried. That's enough when either is a literal, as every
    character of a pattern of secret files is, other than `*`.
    """
    return any(fnmatchcase(c, first) and fnmatchcase(c, second) for c in {*first, *second})


def _ignored(root: Path, paths: list[str]) -> set[str]:
    """The paths that a pattern in one of the tree's `.gitignore` files ignores."""
    given = "".join(f"{path}\0" for path in paths).encode()
    # Exit 1 means git ignores none of them, which is an answer.
    arguments = ("check-ignore", "--no-index", "--verbose", "--non-matching", "-z", "--stdin")
    output = git(root, *arguments, given=given, accepted=(0, 1)).stdout
    fields = output.decode("utf-8", "surrogateescape").split("\0")[:-1]
    if len(fields) != FIELDS * len(paths):
        raise CouldntCheckError(
            f"git check-ignore gave {len(fields)} fields for {len(paths)} paths"
        )
    records = [fields[at : at + FIELDS] for at in range(0, len(fields), FIELDS)]
    return {path for source, _, pattern, path in records if _ignores(source, pattern)}


def _ignores(source: str, pattern: str) -> bool:
    # git names a .gitignore in the tree by its path from the root, and an excludes file outside
    # it by its full path.
    in_the_tree = source != "" and not Path(source).is_absolute()
    return in_the_tree and Path(source).name == IGNORE_FILE and not pattern.startswith("!")
