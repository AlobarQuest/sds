"""Check that no file, and nothing in the git history, holds the shape of a secret.

The files are the ones git tracks and the ones it would track, which aren't ignored. A tracked file
that's been deleted has nothing to read, and its committed text is in the history. The history is
every commit reachable from HEAD: each version of each file, and each commit's message. A finding
names the file, the commit for the history, and the shape's kind. It never holds the matched text.
"""

import os
import re
import stat
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.secret_shapes import kinds_in

SECONDS = 120
# A caller's GIT_DIR, GIT_INDEX_FILE, and the like would point git at another repository.
DROPPED_PREFIX = "GIT_"
OBJECT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


@dataclass
class _History:
    """What the history holds. `paths` maps each object's id to the path it was first seen at."""

    paths: dict[str, str] = field(default_factory=dict)
    versions: int = 0
    commits: int = 0
    problems: list[str] = field(default_factory=list)
    unchecked: list[str] = field(default_factory=list)


def check_secrets(root: Path) -> Found:
    root = root.resolve()
    try:
        _confirm_the_repository(root)
    except CouldntCheckError as error:
        raise CouldntCheckError(f"the files and the history weren't examined: {error}") from error
    count, problems, unchecked = _examine_files(root)
    things = "files"
    try:
        history = _examine_history(root)
    except CouldntCheckError as error:
        # Recorded, so the answer is couldn't check; the files' findings still count.
        unchecked.append(f"the history wasn't examined: {error}")
    else:
        problems += history.problems
        unchecked += history.unchecked
        things = f"files, and {history.versions} versions of files and {history.commits} commits"
    return Found(count, things, tuple(problems), tuple(unchecked))


def _git(root: Path, *arguments: str, given: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    environment = {n: v for n, v in os.environ.items() if not n.startswith(DROPPED_PREFIX)}
    try:
        done = subprocess.run(
            ["git", *arguments],
            cwd=root,
            env=environment,
            input=given,
            capture_output=True,
            timeout=SECONDS,
        )
    except OSError as error:
        raise CouldntCheckError(f"git can't start: {error}") from error
    except subprocess.TimeoutExpired as error:
        raise CouldntCheckError(f"git {arguments[0]} ran past {SECONDS} seconds") from error
    if done.returncode != 0:
        said = done.stderr.decode("utf-8", "replace").strip().splitlines() or ["no output"]
        raise CouldntCheckError(f"git {arguments[0]} exited {done.returncode}: {said[-1]}")
    return done


def _confirm_the_repository(root: Path) -> None:
    """A tree inside another repository, without its own, would have the outer one examined."""
    top = _git(root, "rev-parse", "--show-toplevel").stdout.strip()
    if Path(os.fsdecode(top)).resolve() != root:
        raise CouldntCheckError(f"{root} isn't the top of a git repository")


def _examine_files(root: Path) -> tuple[int, list[str], list[str]]:
    listed = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    paths = sorted(set(listed.stdout.decode("utf-8", "surrogateescape").split("\0")) - {""})
    count, problems = 0, []
    # git lists what it can and warns about a directory it can't open, and still exits 0.
    warnings = listed.stderr.decode("utf-8", "replace").splitlines()
    unchecked = [f"git couldn't list every file: {warning}" for warning in warnings if warning]
    for path in paths:
        try:
            text = _text_of(root / path)
        except FileNotFoundError:
            continue
        except (OSError, CouldntCheckError) as error:
            unchecked.append(f"{path} wasn't examined: {error}")
            continue
        count += 1
        problems += [f"{path} holds a secret's shape: {kind}" for kind in kinds_in(text)]
    return count, problems, unchecked


def _text_of(path: Path) -> str:
    """A link's text is the path it holds, which is what git stores. The shapes are ASCII, so text
    that isn't UTF-8 is still searched."""
    mode = path.lstat().st_mode
    if stat.S_ISLNK(mode):
        return os.readlink(path)
    if not stat.S_ISREG(mode):
        raise CouldntCheckError("it isn't a file")
    return path.read_bytes().decode("utf-8", "replace")


def _examine_history(root: Path) -> _History:
    history = _History()
    if _git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == b"true":
        history.unchecked.append("the history is shallow, so its earlier commits weren't examined")
    listing = _git(root, "rev-list", "--objects", "HEAD").stdout.decode("utf-8", "surrogateescape")
    for line in listing.splitlines():
        object_id, _, path = line.partition(" ")
        history.paths.setdefault(object_id, path)
    given = "".join(f"{object_id}\n" for object_id in history.paths).encode()
    _read_objects(root, _git(root, "cat-file", "--batch", given=given).stdout, history)
    return history


def _read_objects(root: Path, batch: bytes, history: _History) -> None:
    """Read `git cat-file --batch`. Each object is a header, then its bytes and a newline."""
    at = 0
    while at < len(batch):
        end = batch.index(b"\n", at)
        header = batch[at:end].decode("utf-8", "replace").split()
        at = end + 1
        if len(header) != 3:
            history.unchecked.append(f"git can't read the object: {' '.join(header)}")
            continue
        object_id, kind, size = header[0], header[1], int(header[2])
        content = batch[at : at + size].decode("utf-8", "replace")
        at += size + 1
        if kind == "blob":
            history.versions += 1
            path = history.paths[object_id]
            history.problems += _version_problems(root, object_id, path, content)
        elif kind == "commit":
            history.commits += 1
            history.problems += [
                f"the message of commit {object_id[:12]} holds a secret's shape: {shape}"
                for shape in kinds_in(content)
            ]


def _version_problems(root: Path, object_id: str, path: str, content: str) -> list[str]:
    kinds = kinds_in(content)
    if not kinds:
        return []
    commit = _commit_that_added(root, object_id)
    return [f"{path} in {commit} holds a secret's shape: {kind}" for kind in kinds]


def _commit_that_added(root: Path, object_id: str) -> str:
    """Naming the commit helps whoever fixes it. A finding stands without it, and says why."""
    if not OBJECT_ID.fullmatch(object_id):
        return f"a commit git can't name (the object id {object_id!r} isn't one)"
    try:
        found = _git(root, "log", "--format=%H", "--reverse", f"--find-object={object_id}", "HEAD")
    except CouldntCheckError as error:
        return f"a commit git can't name ({error})"
    commits = found.stdout.decode("ascii", "replace").split()
    # git log leaves out what a merge alone added.
    return f"commit {commits[0][:12]}" if commits else "a merge commit git can't name"
