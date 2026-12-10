"""The parse of GitHub's replies for a repository's default branch and for a branch's ref.

The writer and the reader both read the default branch and its commit. Each takes a parsed reply
and raises `CouldntCheck` with a fixed reason that never repeats the reply. Nothing here sends a
request, holds a permit, or sees a token: the caller checks the name for its token between
`default_branch_text` and `a_default_branch`, and gives `HOLDS_THE_TOKEN` when it does.
"""

from typing import Final

from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.repository import a_branch

# What the default branch's head read is asked, in the reader's answer and in the call's read.
HEAD_ASKED: Final = "the default branch's head"
HOLDS_THE_TOKEN: Final = "GitHub's default_branch holds the token"
NOT_A_BRANCH: Final = "GitHub's default_branch isn't a branch's name"
OTHER_REF: Final = "GitHub's ref names another ref"


def default_branch_text(body: dict[str, object]) -> str:
    """The `default_branch` text in GitHub's reply for a repository, not yet checked as a name."""
    return replies.text(body, "default_branch")


def a_default_branch(name: str) -> str:
    """`name`, if it's a branch's name."""
    try:
        return a_branch(name)
    except ValueError:
        # Not swallowed: a name of the wrong shape is couldn't check, with this reason.
        raise CouldntCheck(NOT_A_BRANCH) from None


def ref_commit(body: dict[str, object], branch: str) -> str:
    """The commit a ref of the branch `branch` names, from GitHub's reply about it."""
    if replies.text(body, "ref") != f"refs/heads/{branch}":
        raise CouldntCheck(OTHER_REF)
    target = replies.field(body, "object")
    replies.one_of(target, "type", frozenset({"commit"}))
    return replies.commit(target, "sha")
