"""Verify's check that a candidate leaves alone what the member's own checks run (rule 34).

A member's checks run its workflow files and the scripts in npm's manifest at the candidate's
commit, so a candidate that changes either changes what Verify reads. The check fails a candidate
that changes any path under `.github/` at the member's root, with a reason naming each such path,
or whose manifest's `scripts` differ from its base's, with a reason naming the manifest. It fails
whatever the proposal version may touch: the files check is a separate check. A manifest whose only
change is elsewhere, such as a dependency's version, passes.

The paths are the files read's (every path added, changed, or deleted, and both of a rename's), and
whether the scripts differ is the GitHub module's scripts read (`scripts_call`), asked only when the
manifest is among the paths and no workflow file is (`asks_for_scripts`). No reason repeats a
script, and a path's secret's shape is replaced by its kind (rule 23).
"""

from collections.abc import Collection
from typing import Final

from sds.checks.assigned_secrets import redacted
from sds.checks.result import Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.reader import MANIFEST

CHECK: Final = "the candidate leaves what the member's checks run alone"
WORKFLOWS: Final = ".github"
CHANGES_WORKFLOWS: Final = "the candidate changes files under .github/"
CHANGES_SCRIPTS: Final = f"the candidate changes the scripts in npm's manifest, {MANIFEST}"
SCRIPTS_NOT_READ: Final = "whether the candidate changes the scripts in npm's manifest wasn't read"


def asks_for_scripts(paths: Collection[str]) -> bool:
    """Whether the check needs the scripts read: the manifest changed, and no workflow file did."""
    return MANIFEST in paths and not _workflow_paths(paths)


def check_checks_untouched(paths: Collection[str], scripts: GitHubAnswer[bool] | None) -> Result:
    """The check on the candidate's changed `paths`, and on the scripts read when it was asked.
    `scripts` given when `asks_for_scripts` is false, or missing when it's true, is the caller's
    mistake, and is refused with `ValueError`."""
    if (scripts is not None) is not asks_for_scripts(paths):
        raise ValueError("the scripts read is given exactly when the check asks for it")
    return run_check(CHECK, lambda: _found(paths, scripts))


def couldnt_check(reason: str) -> Result:
    """The check's couldn't check, for paths that couldn't be read, with `reason`."""

    def unread() -> Found:
        raise CouldntCheckError(reason)

    return run_check(CHECK, unread)


def _found(paths: Collection[str], scripts: GitHubAnswer[bool] | None) -> Found:
    things = "changed paths"
    if workflows := _workflow_paths(paths):
        named = redacted(", ".join(sorted(workflows)))
        return Found(len(paths), things, (f"{CHANGES_WORKFLOWS}: {named}",))
    if scripts is None:
        return Found(len(paths), things)
    if scripts.answer is not Read.THE_ANSWER:
        return Found(len(paths), things, unchecked=(SCRIPTS_NOT_READ,))
    return Found(len(paths), things, (CHANGES_SCRIPTS,) if scripts.value else ())


def _workflow_paths(paths: Collection[str]) -> list[str]:
    return [path for path in paths if path.split("/", 1)[0] == WORKFLOWS]
