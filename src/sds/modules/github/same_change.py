"""Whether a rebuilt round's change is the same as the round the client accepted.

The comparison takes two rounds' line-by-line changes as the reader's `lines_changed` gives them,
and answers the same, different, or couldn't check (build quality 2). It reads nothing itself.

The change is the same only when the two reads are equal whole: the same files, and for each its
status, path, a rename's old path, and every line in order, context lines and hunk markers included.
So the same added and removed lines at another place in a file read different. A wrong different
only asks the client again; a wrong same would skip the client's acceptance (rule 10).

Couldn't check, with a reason in fixed words that never repeats a path or a line, is the answer when
either read isn't the answer; when either holds a copied file, since a copy's source isn't kept, so
copies of two different sources with the same lines would read equal; and when either holds no file,
since a rebuild with nothing left to change isn't this comparison's case.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import FileChange

COPY: Final = "copied"
NOT_READ: Final = "a round's line-by-line changes weren't read"
COPIED: Final = "a round copies a file, and a copy's source isn't kept"
NO_FILES: Final = "a round changes no file"

type LinesRead = GitHubAnswer[tuple[FileChange, ...]]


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


def compare(accepted: LinesRead, rebuilt: LinesRead) -> SameChange:
    """Whether `rebuilt`'s change is the same as `accepted`'s, the round the client accepted."""
    if accepted.answer is not Read.THE_ANSWER or rebuilt.answer is not Read.THE_ANSWER:
        return SameChange(Compared.COULDNT_CHECK, NOT_READ)
    both = (accepted.value or (), rebuilt.value or ())
    if any(change.status == COPY for files in both for change in files):
        return SameChange(Compared.COULDNT_CHECK, COPIED)
    if not all(both):
        return SameChange(Compared.COULDNT_CHECK, NO_FILES)
    return SameChange(Compared.THE_SAME if both[0] == both[1] else Compared.DIFFERENT)
