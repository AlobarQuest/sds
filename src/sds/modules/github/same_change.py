"""Whether a rebuilt round's change is the same as the round the client accepted.

The comparison takes each round's line-by-line changes as the reader's `lines_changed` gives them,
and its file modes at its candidate commit as the reader's `file_modes` gives them, and answers the
same, different, or couldn't check (build quality 2). It reads nothing itself.

The change is the same only when the line-by-line changes are identical and each changed file's
mode is identical too (D-139). The line reads have to be equal whole: the same files, and for each
its status, path, a rename's old path, and every line in order, context lines and hunk markers
included. So the same added and removed lines at another place in a file read different. And for
every file either round changed, by its path at the candidate (a rename's new path), the mode at
one round's candidate commit has to be the mode at the other's. A file a round removed has no mode
at its commit, so two rounds that both removed it match on that. A wrong different only asks the
client again; a wrong same would skip the client's acceptance (rule 10).

Couldn't check, with a reason in fixed words that never repeats a path, a line, or a mode, is the
answer when either line read isn't the answer; when either modes read isn't the answer; when either
round holds a copied file, since a copy's source isn't kept, so copies of two different sources with
the same lines would read equal; when either round holds no file, since a rebuild with nothing left
to change isn't this comparison's case; when a modes read wasn't asked for a file either round
changed; and when a round's tree disagrees with its changes: a file it didn't remove that its tree
doesn't hold, or a file it removed that its tree still holds. Any couldn't check outranks different,
so a read that failed is never reported as anything else.
"""

from collections.abc import Collection
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.reader import FileChange, FileMode

COPY: Final = "copied"
REMOVED: Final = "removed"
NOT_READ: Final = "a round's line-by-line changes weren't read"
MODES_NOT_READ: Final = "a round's file modes weren't read"
COPIED: Final = "a round copies a file, and a copy's source isn't kept"
NO_FILES: Final = "a round changes no file"
UNCOVERED: Final = "a round's file modes weren't read for every file either round changed"
TREE_DISAGREES: Final = "a round's tree doesn't agree with the files it changed"

type LinesRead = GitHubAnswer[tuple[FileChange, ...]]
type ModesRead = GitHubAnswer[tuple[FileMode, ...]]


@dataclass(frozen=True)
class Round:
    """One round's line-by-line changes from its base, and its file modes at its candidate."""

    lines: LinesRead
    modes: ModesRead


class Compared(Enum):
    THE_SAME = "the same"
    DIFFERENT = "different"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a comparison has three answers; compare it with `is`")


@dataclass(frozen=True)
class SameChange:
    """A comparison's answer. Only couldn't check says why."""

    answer: Compared
    reason: str = ""

    def __post_init__(self) -> None:
        if (self.answer is Compared.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a comparison has three answers; compare its `answer` with `is`")


def compare(accepted: Round, rebuilt: Round) -> SameChange:
    """Whether `rebuilt`'s change is the same as `accepted`'s, the round the client accepted."""
    try:
        return SameChange(_compared(accepted, rebuilt))
    except CouldntCheck as gap:
        # Not swallowed: a comparison that can't tell gives couldn't check, with a fixed reason.
        return SameChange(Compared.COULDNT_CHECK, str(gap))


def _compared(accepted: Round, rebuilt: Round) -> Compared:
    rounds = (accepted, rebuilt)
    if any(each.lines.answer is not Read.THE_ANSWER for each in rounds):
        raise CouldntCheck(NOT_READ)
    if any(each.modes.answer is not Read.THE_ANSWER for each in rounds):
        raise CouldntCheck(MODES_NOT_READ)
    both = tuple(each.lines.value or () for each in rounds)
    if any(change.status == COPY for files in both for change in files):
        raise CouldntCheck(COPIED)
    if not all(both):
        raise CouldntCheck(NO_FILES)
    paths = sorted({change.path for files in both for change in files})
    modes = [_modes_of(each, paths) for each in rounds]
    return Compared.THE_SAME if both[0] == both[1] and modes[0] == modes[1] else Compared.DIFFERENT


def _modes_of(round_: Round, paths: Collection[str]) -> tuple[str | None, ...]:
    """`round_`'s mode for each of `paths`, in order, each checked against what `round_` changed."""
    found = {each.path: each.mode for each in round_.modes.value or ()}
    if not set(paths) <= set(found):
        raise CouldntCheck(UNCOVERED)
    removed = {change.path for change in round_.lines.value or () if change.status == REMOVED}
    if any((path in removed) is not (found[path] is None) for path in paths):
        raise CouldntCheck(TREE_DISAGREES)
    return tuple(found[path] for path in paths)
