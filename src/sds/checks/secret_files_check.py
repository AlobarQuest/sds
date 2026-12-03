"""Check that the tree's own `.gitignore` files ignore each pattern of secret files.

For each pattern, git is asked about a path it names at the root and one folder down, so a pattern
anchored to the root alone fails. Git also reads `.git/info/exclude` and the person's excludes
files, which don't travel with the repository: a path counts as ignored only when the pattern that
decides it is in a `.gitignore` in the tree, and doesn't un-ignore it with `!`. A finding names the
pattern and the paths that aren't ignored.
"""

from pathlib import Path

from sds.checks.git import confirm_the_repository, git
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.secret_files import SECRET_FILES

THINGS = "patterns of secret files"
IGNORE_FILE = ".gitignore"
# A record of `check-ignore --verbose -z` is the source, its line, the pattern, and the path.
FIELDS = 4


def check_secret_files_ignored(root: Path) -> Found:
    root = root.resolve()
    probes = {pattern: _probes(pattern) for pattern in SECRET_FILES}
    try:
        confirm_the_repository(root)
        ignored = _ignored(root, [path for paths in probes.values() for path in paths])
    except CouldntCheckError as error:
        raise CouldntCheckError(f"no pattern of secret files was examined: {error}") from error
    problems = []
    for pattern, paths in probes.items():
        missed = [path for path in paths if path not in ignored]
        if missed:
            problems.append(f"{pattern} isn't ignored: {', '.join(missed)}")
    return Found(len(probes), THINGS, tuple(problems))


def _probes(pattern: str) -> tuple[str, str]:
    name = pattern.replace("*", "x")
    return name, f"x/{name}"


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
