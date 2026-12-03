"""Check that the tree's own `.gitignore` files ignore each pattern of secret files.

For each pattern, git is asked about a path it names at the root and in two folders, so a pattern
anchored to the root alone fails, and so does a rule for one folder. Git also reads
`.git/info/exclude` and the person's excludes files, which don't travel with the repository: a path
counts as ignored only when the pattern that decides it is in a `.gitignore` in the tree, and
doesn't un-ignore it with `!`. A finding names the pattern and the paths that aren't ignored.

The probes can't find every negation, such as `!production.env`, so each of the tree's `.gitignore`
files is read too. A negation is a finding when some name could match both its last path part and
a pattern. The finding names the pattern, the file, and the line, not the line's text.
"""

import os
import re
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
# A glob is read as tokens: one of these two, or a character that stands for itself.
ANY_RUN = "any run"
ANY_ONE = "any one"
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
    """The tree's `.gitignore` files: tracked, and untracked outside an ignored folder.

    git reads an untracked `.gitignore` that is itself ignored, so the second call lists those.
    With `--directory` it names an ignored folder rather than what's inside, and the name filter
    drops that.
    """
    paths = []
    for which in (("--cached", "--others"), ("--others", "--ignored", "--directory")):
        arguments = ("ls-files", *which, "--exclude-standard", "-z")
        output = git(root, *arguments, "--", f":(glob)**/{IGNORE_FILE}").stdout
        paths.extend(os.fsdecode(path) for path in output.split(b"\0")[:-1])
    # A file with unmerged changes is listed once for each version.
    return sorted({path for path in paths if Path(path).name == IGNORE_FILE})


def _negations(ignore_file: str, text: str) -> list[str]:
    found = []
    for number, line in enumerate(text.removeprefix("\ufeff").split("\n"), start=1):
        line = TRAILING_SPACES.sub("", line.removesuffix("\r"))
        if not line.startswith("!"):
            continue
        # Case is folded, as git folds it where `core.ignoreCase` is set, so the answer is the same
        # on every machine. A negation ending in / names only folders, and a file in one is still
        # ignored: its last part is empty, which matches no pattern.
        tokens = _tokens(line[1:].lower())
        last_slash = max((at for at, token in enumerate(tokens) if token == "/"), default=-1)
        name = tokens[last_slash + 1 :]
        for pattern in SECRET_FILES:
            if _overlap(name, _tokens(pattern.lower())):
                found.append(f"{pattern} is un-ignored at {ignore_file} line {number}")
    return found


def _tokens(pattern: str) -> tuple[str, ...]:
    """A glob's tokens, as git reads them: `\\c` is `c`, and a `[` that isn't closed is itself.

    A bracket is read as any one character, whatever it holds, so a finding can be wider than git
    but never narrower.
    """
    tokens: list[str] = []
    at = 0
    while at < len(pattern):
        end = _bracket_end(pattern, at) if pattern[at] == "[" else -1
        if pattern[at] == "\\" and at + 1 < len(pattern):
            tokens.append(pattern[at + 1])
            at += 2
        elif end != -1:
            tokens.append(ANY_ONE)
            at = end + 1
        elif pattern[at] == "*":
            if tokens[-1:] != [ANY_RUN]:
                tokens.append(ANY_RUN)
            at += 1
        else:
            tokens.append(ANY_ONE if pattern[at] == "?" else pattern[at])
            at += 1
    return tuple(tokens)


def _bracket_end(pattern: str, at: int) -> int:
    """Where git closes the bracket that opens at `at`, or -1.

    A `]` first, or after `!` or `^`, is a member; `\\` escapes the next character; and a class
    such as `[:lower:]` runs to its `:]`.
    """
    at += 2 if pattern[at + 1 : at + 2] in ("!", "^") else 1
    at += 1 if pattern[at : at + 1] == "]" else 0
    while at < len(pattern):
        close = pattern.find(":]", at + 2) if pattern.startswith("[:", at) else -1
        if pattern[at] == "]":
            return at
        at = close + 2 if close != -1 else at + (2 if pattern[at] == "\\" else 1)
    return -1


def _overlap(first: tuple[str, ...], second: tuple[str, ...]) -> bool:
    """Whether some name could match both globs."""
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
                fits = ANY_ONE in (first[i], second[j]) or first[i] == second[j]
                can[i][j] = fits and can[i + 1][j + 1]
    return can[0][0]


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
