"""A clone of an app's repository, read and never changed, for the readiness report (rule 30).

`clone_at` takes a folder that `git clone` made, at its default branch's head, and refuses any
other: what's read has to be what GitHub's default branch held when it was cloned. Git's own files
are read as text. No git command is run, since a repository's own settings can name a program for
git to run, and nothing in the folder is run.

A file is opened one folder at a time from the root, and no symbolic link is followed, so nothing
outside the folder is read. What isn't a plain file couldn't be checked, and one over the cap, or
that isn't UTF-8 text, can't be used: both as `GitHubReader` answers. `Clone` meets the readiness
checks' `ReadsTheRepository` this way, on the same parse of npm's files. What only GitHub knows, the
default branch's protection, is couldn't check.

`sources` gives the app's own JavaScript and TypeScript files, less its tests and what tools write,
up to a limit on their number and size. It says whether every one was read.
"""

import os
import re
import stat
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read, Unusable
from sds.modules.github.branch_rule import Protection
from sds.modules.github.reader import LOCK_FILE, MANIFEST, locked_versions_in
from sds.modules.github.repository import Repository, a_branch, a_commit
from sds.modules.github.whole_file import LARGEST_FILE, refuse_too_large, utf8_text

ONLY_GITHUB_KNOWS: Final = "a clone doesn't hold it, and only GitHub knows"
GIT: Final = ".git"
REF: Final = "ref: "
ORIGIN: Final = "refs/remotes/origin/"
OWN: Final = "refs/heads/"
ORIGIN_SECTION: Final = '[remote "origin"]'
GITHUB_ADDRESS: Final = re.compile(
    r"\s*url\s*=\s*(?:https://(?:[^@/\s]*@)?github\.com/|(?:ssh://)?git@github\.com[:/])"
    r"(?P<owner>[^/\s]+)/(?P<name>[^/\s]+?)(?:\.git)?/?\s*"
)

SOURCE_SUFFIXES: Final = frozenset({".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx"})
NOT_THE_APPS: Final = frozenset(
    {GIT, "node_modules", "dist", "build", "coverage", "vendor", ".next", ".output"}
)
TESTS: Final = frozenset({"test", "tests", "__tests__", "e2e", "spec"})
A_TEST: Final = re.compile(r".+\.(?:test|spec)\.\w+")
MOST_SOURCES: Final = 5000
MOST_SOURCE_BYTES: Final = 32 * 1024 * 1024


class NotACloneError(ValueError):
    """The folder isn't a clone at its default branch's head. The message never names what's in
    it."""


@dataclass(frozen=True)
class Sources:
    """The app's source files, each by its path and text. `whole` is false when one wasn't read."""

    files: tuple[tuple[str, str], ...]
    whole: bool


@dataclass(frozen=True)
class Clone:
    """`branch` is the default branch, `head` its commit, and `repository` the GitHub repository it
    was cloned from, or None when that isn't known."""

    root: Path
    branch: str
    head: str
    repository: Repository | None = field(default=None)

    def text(self, path: str, what: str) -> GitHubAnswer[str]:
        """The text of the file at `path`, which reasons call `what`."""
        return _answer(what, lambda: utf8_text(_bytes_at(self.root, path, what), what))

    def names_in(self, folder: str) -> GitHubAnswer[tuple[str, ...]]:
        """The names in the folder at `folder`, or at the root for "", in order."""

        def read() -> tuple[str, ...]:
            opened = _folder(self.root, folder.split("/") if folder else [])
            try:
                return tuple(sorted(os.listdir(opened)))
            finally:
                os.close(opened)

        return _answer("a folder of the app's", read)

    def sources(self) -> Sources:
        files: list[tuple[str, str]] = []
        size, whole = 0, True
        for path in self._source_paths():
            if path is None or len(files) == MOST_SOURCES or size > MOST_SOURCE_BYTES:
                whole = False
                if path is None:
                    continue
                break
            read = self.text(path, "a source file")
            if read.value is None:
                whole = False
                continue
            size += len(read.value)
            files.append((path, read.value))
        return Sources(tuple(files), whole)

    def _source_paths(self) -> Iterator[str | None]:
        """Each source file's path, in order, and None for a folder that isn't read."""
        unread: list[OSError] = []
        for directory, folders, names in os.walk(self.root, onerror=unread.append):
            here = Path(directory)
            own = sorted(name for name in folders if name not in NOT_THE_APPS | TESTS)
            folders[:] = [name for name in own if not (here / name).is_symlink()]
            yield from [None] * (len(own) - len(folders))
            for name in sorted(names):
                if Path(name).suffix in SOURCE_SUFFIXES and A_TEST.fullmatch(name) is None:
                    yield (here / name).relative_to(self.root).as_posix()
        yield from [None] * len(unread)

    # The readiness checks' reads of the repository, as `GitHubReader` gives them.

    def default_branch(self) -> GitHubAnswer[str]:
        return GitHubAnswer("the default branch's name", Read.THE_ANSWER, self.branch)

    def default_branch_head(self) -> GitHubAnswer[str]:
        return GitHubAnswer("the default branch's head", Read.THE_ANSWER, self.head)

    def protection(self, branch: str) -> GitHubAnswer[Protection]:
        return GitHubAnswer("the branch's protection", Read.COULDNT_CHECK, reason=ONLY_GITHUB_KNOWS)

    def file_at(self, commit: str, path: str) -> GitHubAnswer[str]:
        def read() -> str:
            _bytes_at(self.root, path, "the file")
            return path

        return _answer("the file", read)

    def manifest_text(self, commit: str) -> GitHubAnswer[str]:
        return self.text(MANIFEST, "the manifest")

    def locked_versions(self, commit: str, names: Iterable[str]) -> GitHubAnswer[dict[str, str]]:
        def read() -> dict[str, str]:
            what = "the lock file"
            return locked_versions_in(utf8_text(_bytes_at(self.root, LOCK_FILE, what), what), names)

        return _answer("the versions locked", read)


def clone_at(folder: Path) -> Clone:
    root = Path(os.path.realpath(folder))
    if not (root / GIT).is_dir():
        raise NotACloneError("the folder isn't a git clone")
    named = _git_text(root, f"{ORIGIN}HEAD") or ""
    branch = named.removeprefix(REF + ORIGIN)
    try:
        a_branch(branch)
        head = a_commit(_commit(root, ORIGIN + branch))
    except ValueError:
        # Not swallowed: refused in fixed words, which repeat nothing of git's files.
        raise NotACloneError("the clone doesn't say which branch is the default") from None
    if _git_text(root, "HEAD") != REF + OWN + branch or _commit(root, OWN + branch) != head:
        raise NotACloneError("the clone isn't at its default branch's head")
    return Clone(root, branch, head, _repository(root))


def _git_text(root: Path, path: str) -> str | None:
    read = _answer("git's file", lambda: _bytes_at(root, f"{GIT}/{path}", "git's file").decode())
    return None if read.value is None else read.value.strip()


def _commit(root: Path, ref: str) -> str | None:
    """The commit `ref` is at: its own file's, or git's one file of packed refs."""
    own = _git_text(root, ref)
    if own is not None:
        return own
    lines = (_git_text(root, "packed-refs") or "").splitlines()
    return next((line.split(" ")[0] for line in lines if line.endswith(f" {ref}")), None)


def _repository(root: Path) -> Repository | None:
    """The GitHub repository `origin` names. Its address can hold a credential, so only the owner
    and the name are kept."""
    section = ""
    for line in (_git_text(root, "config") or "").splitlines():
        if line.startswith("["):
            section = line.strip()
        elif section == ORIGIN_SECTION and (found := GITHUB_ADDRESS.fullmatch(line)):
            try:
                return Repository(found["owner"], found["name"])
            except ValueError:
                # Not swallowed: an address of another shape names no repository, which the draft
                # leaves as a question.
                return None
    return None


def _answer[T](asked: str, read: Callable[[], T]) -> GitHubAnswer[T]:
    try:
        return GitHubAnswer(asked, Read.THE_ANSWER, read())
    except FileNotFoundError:
        # Not swallowed: not there is the answer.
        return GitHubAnswer(asked, Read.NOT_THERE)
    except CouldntCheck as gap:
        # Not swallowed: couldn't check, with its fixed reason.
        unusable = isinstance(gap, Unusable)
        return GitHubAnswer(asked, Read.COULDNT_CHECK, reason=str(gap), unusable=unusable)
    except (OSError, ValueError) as error:
        # Not swallowed: couldn't check, by the error's type alone. A symbolic link is an OSError.
        why = f"it isn't a plain file that can be read: {type(error).__name__}"
        return GitHubAnswer(asked, Read.COULDNT_CHECK, reason=why)


def _folder(root: Path, folders: list[str]) -> int:
    """The folder `folders` leads to from `root`, opened, with no symbolic link followed."""
    opened = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    for name in folders:
        outer = opened
        try:
            opened = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=outer)
        finally:
            os.close(outer)
    return opened


def _bytes_at(root: Path, path: str, what: str) -> bytes:
    *folders, name = path.split("/")
    folder = _folder(root, folders)
    try:
        # Without waiting: opening a pipe otherwise waits for something to write to it.
        file = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
    finally:
        os.close(folder)
    with os.fdopen(file, "rb") as opened:
        about = os.fstat(file)
        if not stat.S_ISREG(about.st_mode):
            raise CouldntCheck("it isn't a plain file")
        refuse_too_large(about.st_size, what)
        raw = opened.read(LARGEST_FILE + 1)
    refuse_too_large(len(raw), what)
    return raw
