"""What one of onboarding's readiness checks found for one item, before it's part of a feature's
answer."""

from dataclasses import dataclass
from typing import Final

from sds.members_and_directives.readiness import AddedBy, Missing, Unread
from sds.modules.github.answers import GitHubAnswer


@dataclass(frozen=True)
class Found:
    """One item's check: passed with neither, failed with what's missing alone, couldn't check
    with what's unread, and what's missing too where that's known."""

    missing: Missing | None = None
    unread: Unread | None = None


PASSED: Final = Found()


def lacks(what: str) -> Found:
    return Found(missing=Missing(what, AddedBy.OUTSIDE_SDS))


def couldnt_read(read: GitHubAnswer[object]) -> Found:
    """A GitHub read that didn't give the answer, with its reason and status."""
    return Found(unread=Unread(read.asked, read.reason or read.answer.value, read.status))
