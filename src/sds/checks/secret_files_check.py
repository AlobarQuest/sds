"""Check that the tree's own `.gitignore` files ignore each pattern of secret files.

For each pattern, git is asked about a path it names at the root and in two folders, and names the
rule that decides each. A path counts as ignored only when that rule covers the whole pattern in
every folder: it's in the root `.gitignore`, isn't bound to a folder, and matches every name the
pattern matches. Git also reads `.git/info/exclude` and the person's excludes files, which don't
travel with the repository, so a rule there doesn't count. A finding names the pattern, and each
path, with the file and line of the rule git named for it when that rule ignores it but is narrower.

The probes can't find every negation, such as `!production.env`, so each of the tree's `.gitignore`
files is read too. A negation is a finding when some name could match both its last path part and
a pattern. The finding names the pattern, the file, and the line, not the line's text.

Every `.gitignore` in the tree, ignored or not, is read before git is asked anything that reads its
rules. When a line is longer than `LONGEST_LINE_BYTES`, git isn't asked: the check names the file
and line, not the line's text, and couldn't check.
"""

import os
import stat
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
# A rule that starts with this matches in every folder, as one with no `/` does.
ANY_DEPTH = "**/"
# A glob is read as tokens: one of these, or a character that stands for itself.
ANY_RUN = "any run"
ANY_ONE = "any one"
# A bracket in a rule is read as matching no character, so a rule's reach is never overstated.
BRACKET = "a bracket"
# A character no rule names, which only a rule's `*` and `?` match.
UNNAMED = "an unnamed character"
# The longest `.gitignore` line handed to git. git's matching grows with the square of a line of
# many `**/`: 1.1 s at 20,003 bytes, 26.5 s at 100,004, and a crash past about 200,000.
LONGEST_LINE_BYTES = 10_000
# A record of `check-ignore --verbose -z` is the source, its line, the pattern, and the path.
FIELDS = 4


def check_secret_files_ignored(root: Path) -> Found:
    root = root.resolve()
    probes = {pattern: _probes(pattern) for pattern in SECRET_FILES}
    try:
        confirm_the_repository(root)
        read = {name: _read(root / name) for name in _every_ignore_file(root)}
        too_long = [
            entry
            for name, data in read.items()
            if isinstance(data, bytes)
            for entry in _too_long(name, data)
        ]
        if too_long:
            return Found(len(probes), THINGS, (), tuple(too_long))
        ignore_files = _ignore_files(root)
        rules = _rules(root, [path for paths in probes.values() for path in paths])
    except CouldntCheckError as error:
        raise CouldntCheckError(f"no pattern of secret files was examined: {error}") from error
    problems = []
    for pattern, paths in probes.items():
        problems.extend(_uncovered(pattern, {path: rules[path] for path in paths}))
    unread = []
    for ignore_file in ignore_files:
        # The first listing holds every file git reads, unless one appeared between the listings.
        data = read.get(ignore_file, "it appeared after the bound was checked")
        if isinstance(data, str):
            unread.append(f"{ignore_file} can't be read: {data}")
            continue
        problems.extend(_negations(ignore_file, data.decode("utf-8", "surrogateescape")))
    return Found(len(probes), THINGS, tuple(problems), tuple(unread))


def _probes(pattern: str) -> tuple[str, ...]:
    name = pattern.replace("*", PROBE_NAME)
    return name, *(f"{folder}/{name}" for folder in PROBE_FOLDERS)


def _every_ignore_file(root: Path) -> list[str]:
    """Every `.gitignore` in the index or the tree, in an ignored folder or not.

    Listed without the excludes, so git reads no rule to list them.
    """
    return sorted(_listed(root, "--cached", "--others"))


def _ignore_files(root: Path) -> list[str]:
    """The tree's `.gitignore` files: tracked, and untracked outside an ignored folder.

    git reads an untracked `.gitignore` that is itself ignored, so the second call lists those.
    With `--directory` it names an ignored folder rather than what's inside, and the name filter
    drops that.
    """
    listed = _listed(root, "--cached", "--others", "--exclude-standard")
    listed |= _listed(root, "--others", "--ignored", "--directory", "--exclude-standard")
    return sorted(listed)


def _listed(root: Path, *which: str) -> set[str]:
    # A file with unmerged changes is listed once for each version.
    output = git(root, "ls-files", *which, "-z", "--", f":(glob)**/{IGNORE_FILE}").stdout
    paths = (os.fsdecode(path) for path in output.split(b"\0")[:-1])
    return {path for path in paths if Path(path).name == IGNORE_FILE}


def _read(path: Path) -> bytes | str:
    """The file's bytes, or why they can't be read.

    Read only if it's a regular file: a FIFO or a device it links to would hold the read without
    end, outside git's time limit.
    """
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return "it isn't a regular file"
        return path.read_bytes()
    except OSError as error:
        return error.strerror or str(error)


def _too_long(ignore_file: str, data: bytes) -> list[str]:
    """An entry for each line longer than `LONGEST_LINE_BYTES`, named by number, not its text."""
    reason = f"is longer than {LONGEST_LINE_BYTES} bytes, so git wasn't asked"
    return [
        f"{ignore_file} line {number} {reason}"
        for number, line in enumerate(data.split(b"\n"), start=1)
        if len(line) > LONGEST_LINE_BYTES
    ]


def _negations(ignore_file: str, text: str) -> list[str]:
    found = []
    for number, line in enumerate(text.removeprefix("\ufeff").split("\n"), start=1):
        line = _trim(line.removesuffix("\r"))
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


def _trim(line: str) -> str:
    """The line without its trailing spaces, as git reads it: a backslash keeps the one after it.

    Backslashes pair up, so only an odd run of them before the spaces escapes the first space.
    """
    kept = line.rstrip(" ")
    escaped = (len(kept) - len(kept.rstrip("\\"))) % 2 == 1
    return line[: len(kept) + 1] if escaped and len(kept) < len(line) else kept


def _tokens(pattern: str, bracket: str = ANY_ONE) -> tuple[str, ...]:
    """A glob's tokens, as git reads them: `\\c` is `c`, and a `[` that isn't closed is itself.

    A bracket is read as one `bracket` token, whatever it holds. As `ANY_ONE`, a negation's finding
    can be wider than git but never narrower.
    """
    tokens: list[str] = []
    ends = _scan_ends(pattern)
    at = 0
    while at < len(pattern):
        end = _bracket_end(pattern, at, ends) if pattern[at] == "[" else -1
        if pattern[at] == "\\" and at + 1 < len(pattern):
            tokens.append(pattern[at + 1])
            at += 2
        elif end != -1:
            tokens.append(bracket)
            at = end + 1
        elif pattern[at] == "*":
            if tokens[-1:] != [ANY_RUN]:
                tokens.append(ANY_RUN)
            at += 1
        else:
            tokens.append(ANY_ONE if pattern[at] == "?" else pattern[at])
            at += 1
    return tuple(tokens)


def _bracket_end(pattern: str, at: int, ends: list[int]) -> int:
    """Where git closes the bracket that opens at `at`, or -1. A `]` first, or after `!` or `^`,
    is a member."""
    at += 2 if pattern[at + 1 : at + 2] in ("!", "^") else 1
    at += 1 if pattern[at : at + 1] == "]" else 0
    return ends[at]


def _scan_ends(pattern: str) -> list[int]:
    """For each point, the `]` that a scan for a bracket's end from there stops at, or -1.

    `\\` escapes the next character, and a class such as `[:lower:]` runs to its `:]`. Filled from
    the end once, so a line of many `[` that aren't closed is read in one pass, not one for each.
    """
    size = len(pattern)
    class_ends = [-1] * (size + 2)
    ends = [-1] * (size + 3)
    for at in reversed(range(size)):
        class_ends[at] = at if pattern.startswith(":]", at) else class_ends[at + 1]
        if pattern[at] == "]":
            ends[at] = at
        elif pattern.startswith("[:", at) and class_ends[at + 2] != -1:
            ends[at] = ends[class_ends[at + 2] + 2]
        else:
            ends[at] = ends[at + (2 if pattern[at] == "\\" else 1)]
    return ends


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


def _rules(root: Path, paths: list[str]) -> dict[str, tuple[str, str, str] | None]:
    """For each path, the source, line, and text of the rule that decides it, or None."""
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
    return {path: (source, line, rule) if source else None for source, line, rule, path in records}


def _uncovered(pattern: str, rules: dict[str, tuple[str, str, str] | None]) -> list[str]:
    """A finding for the probes no rule in the tree ignores, and one for the probes a narrower
    rule ignores."""
    missed, narrow = [], []
    for path, rule in rules.items():
        if rule is None or not _in_the_tree(rule[0]) or rule[2].startswith("!"):
            missed.append(path)
        elif not _covers(rule, pattern):
            narrow.append(f"{path} by {rule[0]} line {rule[1]}")
    found = [f"{pattern} isn't ignored: {', '.join(missed)}"] if missed else []
    return found + ([f"{pattern} isn't ignored everywhere: {', '.join(narrow)}"] if narrow else [])


def _in_the_tree(source: str) -> bool:
    # git names a .gitignore in the tree by its path from the root, and an excludes file outside it
    # by its full path. A rule outside the tree doesn't travel with the repository.
    return Path(source).name == IGNORE_FILE and not Path(source).is_absolute()


def _covers(rule: tuple[str, str, str], pattern: str) -> bool:
    """Whether the rule ignores every name the pattern matches, in every folder (`gitignore(5)`).

    git names the root `.gitignore` as it's named here, and a nested one covers only its folder. A
    leading `**/` or `/**/` matches in every folder. Any `/` left, or a negation's `!`, is a
    character no name holds or starts with, so a rule bound to a folder, one ending in `/`, or a
    negation matches no name the pattern does.
    """
    if rule[0] != IGNORE_FILE:
        return False
    text = rule[2]
    # The leading `**/` are counted, then cut once, so a rule of many takes time in its length.
    start = 1 if text.startswith(f"/{ANY_DEPTH}") else 0
    while text.startswith(ANY_DEPTH, start):
        start += len(ANY_DEPTH)
    return _every_name(_tokens(text[start:], BRACKET), _tokens(pattern)[1:])


def _every_name(rule: tuple[str, ...], suffix: tuple[str, ...]) -> bool:
    """Whether a rule matches every name made of any run of characters, then `suffix`.

    A run of characters the rule doesn't name is the hardest to match: only `*` and `?` take them.
    Once a run is longer than the rule's tokens other than `*`, a `*` takes one of its characters,
    and so can take one more as well, so the runs up to that length settle every longer one.
    """
    fixed = sum(token != ANY_RUN for token in rule)
    return all(_overlap((UNNAMED,) * run + suffix, rule) for run in range(fixed + 2))
