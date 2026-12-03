"""Check that the tree's own `.gitignore` files ignore each pattern of secret files.

For each pattern, git is asked about a path it names at the root and in two folders, so a pattern
anchored to the root alone fails, and so does a rule for one folder. Git also reads
`.git/info/exclude` and the person's excludes files, which don't travel with the repository: a path
counts as ignored only when the pattern that decides it is in a `.gitignore` in the tree, and
doesn't un-ignore it with `!`. A finding names the pattern and the paths that aren't ignored.

The probes can't find every negation, such as `!production.env`, so each of the tree's `.gitignore`
files is read too. A negation whose last path part and a pattern match, either way round by glob,
is a finding that names the pattern, the file, and the line.
"""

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
# git's rules for a line: a backslash makes the next character literal, and trailing spaces that
# aren't escaped are dropped.
ESCAPED = re.compile(r"\\(.)")
TRAILING_SPACES = re.compile(r"(?<!\\) +$")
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
        # part is empty, which matches no pattern.
        name = ESCAPED.sub(r"\1", line[1:].rsplit("/", 1)[-1])
        for pattern in SECRET_FILES:
            if fnmatchcase(name, pattern) or fnmatchcase(pattern, name):
                found.append(f"{pattern} is un-ignored at {ignore_file} line {number}")
    return found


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
