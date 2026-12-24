"""Onboarding's readiness checks for Update: whether the later stages can serve the member's
dependency updates.

- The footprint names npm.
- npm's manifest and lock file at the default branch's head are read through the same reader and
  toolchain module the later stages use, so what passes here is what they can serve: no workspaces,
  each direct dependency's version in a form Make keeps, and each one locked at a full version. A
  file over the reader's cap, or one that was read and can't be used, is missing in a usable form.
- The default branch requires at least one check in its protection, which is where Verify reads
  them, and no review, since no person approves SDS's changes there. No ruleset on it refuses the
  way SDS merges, which follows the protection alone.
- No check that runs on a pushed branch holds a production secret, by the Warden's answer in the
  onboarding file. SDS's branches run those checks before a person has seen the change.
- Every check the default branch requires ran on a branch SDS pushed. That branch is pushed only
  when the Warden's answer is no and the required checks could be read.

Each missing item is in words the client can act on. It names a dependency only in npm's form, and
a check only in a check's, and never repeats a version's text, which can hold a credential.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from sds.checks.result import Answer
from sds.checks.run_check import CouldntCheckError
from sds.members_and_directives.readiness import Unread
from sds.members_and_directives.readiness_found import HEAD, PASSED, Found, couldnt_read, lacks
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_rule import Protection
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.pushed_checks import Ran
from sds.modules.github.reader import LOCK_FILE, MANIFEST, NO_ENTRY
from sds.modules.toolchain.npm import Refusal, direct_dependencies, has_workspaces, refusals
from sds.verify.major_version import is_a_full_version

# How many names one item gives before it says how many more there are.
MOST_NAMES: Final = 10

NPM_ITEM: Final = "the footprint naming npm, the toolchain SDS reads"
MANIFEST_ITEM: Final = f"npm's manifest, {MANIFEST}, at the default branch"
LOCK_FILE_ITEM: Final = f"npm's lock file, {LOCK_FILE}, at the default branch"
WORKSPACES_ITEM: Final = (
    f"a {MANIFEST} with no workspaces: SDS updates a repository that holds one npm project"
)
CHECKS_ITEM: Final = (
    "the member's checks in its CI, required by its default branch's branch protection: SDS doesn't"
    " count a check that only a ruleset requires"
)
MERGE_ITEM: Final = (
    "a default branch SDS can merge into: a ruleset on it requires a merge queue, or a pull request"
    " that its branch protection doesn't. Turn the merge queue off, and require the pull request in"
    " branch protection too"
)
REVIEW_ITEM: Final = (
    "a default branch that takes a change with no person's review: SDS merges a change once its"
    " checks pass, so turn the required review off"
)
SECRETS_ITEM: Final = (
    "checks that hold no production secret: at least one workflow that runs on a pushed branch"
    " holds one. Give it a test-only secret instead, or move the production secret to a workflow"
    " that runs only to deploy from the default branch"
)
RUN_THEM: Final = (
    "Have the checks run on a push to any branch whose name starts with sds/, not only on a pull"
    " request"
)
NONE_RAN_ITEM: Final = (
    f"checks that run on the branches SDS pushes: none ran on the one it pushed. {RUN_THEM}"
)
PUSHED: Final = "whether the member's checks run on a branch SDS pushes"
NOT_PUSHED: Final = "SDS pushes no branch while a check that runs on one holds a production secret"

type PushedChecks = Callable[[str, tuple[RequiredCheck, ...]], Ran]


class ReadsNpmsFiles(Protocol):
    """The GitHub reader's reads of npm's two files."""

    def manifest_text(self, commit: str) -> GitHubAnswer[str]: ...
    def locked_versions(
        self, commit: str, names: Iterable[str]
    ) -> GitHubAnswer[dict[str, str]]: ...


def update_readiness(
    npm: bool,
    checks_hold_secrets: bool,
    repository: ReadsNpmsFiles,
    pushed_checks: PushedChecks,
    head: GitHubAnswer[str],
    protection: Protection | Found,
) -> list[Found]:
    """Each item Update needs, for a footprint that names `npm` or doesn't."""
    found = [lacks(SECRETS_ITEM)] if checks_hold_secrets else []
    if not npm:
        found.append(lacks(NPM_ITEM))
    elif head.answer is not Read.THE_ANSWER or head.value is None:
        found.append(couldnt_read(HEAD, head))
    else:
        found += npms_files(repository, head.value)
    if isinstance(protection, Found):
        found.append(protection)
    else:
        found.append(PASSED if protection.required else lacks(CHECKS_ITEM))
        found.append(lacks(REVIEW_ITEM) if protection.review else PASSED)
        found.append(lacks(MERGE_ITEM) if protection.merge_refused else PASSED)
    if checks_hold_secrets:
        found.append(Found(unread=Unread(PUSHED, NOT_PUSHED)))
    elif npm and head.value is not None and isinstance(protection, Protection):
        required = protection.required + protection.by_ruleset
        found.append(_ran(pushed_checks(head.value, required)))
    return found


def npms_kind(repository: ReadsNpmsFiles, head: str) -> list[Found]:
    """What npm's manifest and lock file at `head` lack to be of the kind SDS serves. The lock file
    is judged as `npms_files` judges it. One dependency SDS can't update keeps no app from being
    served: only `npms_files` names it."""
    read = _npms_read(repository, head)
    return [read.found, _lock(read.locked)]


def npms_files(repository: ReadsNpmsFiles, head: str) -> list[Found]:
    """What npm's manifest and lock file at `head` lack for the later stages to serve them."""
    read = _npms_read(repository, head)
    kinds = [kind for kind in Refusal if kind in read.refused.values()]
    items = [
        lacks(_kept(kind, [name for name, why in read.refused.items() if why is kind]))
        for kind in kinds
    ]
    return [read.found, *items, _lock(read.locked), _full_versions(read.locked)]


@dataclass(frozen=True)
class _NpmsRead:
    """`found` is what the manifest lacks, `refused` each direct dependency SDS can't update, and
    `locked` the lock file's answer about the others: about none, when the manifest lacks
    something."""

    found: Found
    refused: Mapping[str, Refusal]
    locked: GitHubAnswer[dict[str, str]]


def _npms_read(repository: ReadsNpmsFiles, head: str) -> _NpmsRead:
    manifest = repository.manifest_text(head)
    found = _manifest(manifest)
    if manifest.value is None or found != PASSED:
        return _NpmsRead(found, {}, repository.locked_versions(head, ()))
    refused = refusals(manifest.value)
    names = sorted(direct_dependencies(manifest.value) - set(refused))
    return _NpmsRead(found, refused, repository.locked_versions(head, names))


def _manifest(manifest: GitHubAnswer[str]) -> Found:
    """Whether npm's manifest is there, in a form the toolchain module reads, with no workspaces."""
    if manifest.answer is not Read.THE_ANSWER or manifest.value is None:
        return _unserved(manifest, MANIFEST_ITEM, MANIFEST)
    try:
        refusals(manifest.value)
        workspaces = has_workspaces(manifest.value)
    except CouldntCheckError as error:
        # Not swallowed: the manifest was read whole, so it's missing in a form npm reads, with
        # the toolchain module's fixed reason.
        return lacks(_usable(MANIFEST, str(error)))
    return lacks(WORKSPACES_ITEM) if workspaces else PASSED


def _kept(refusal: Refusal, names: list[str]) -> str:
    """What a manifest lacks where the toolchain module refuses `names` for `refusal`."""
    if refusal is Refusal.NOT_A_KEPT_FORM:
        return (
            f"a full version in {MANIFEST}, such as 1.2.3, ^1.2.3, or ~1.2.3, for {listed(names)}"
        )
    if refusal is Refusal.IN_MORE_THAN_ONE_SECTION:
        return f"one section of {MANIFEST} alone, not several, for {listed(names)}"
    # Any other refusal names no dependency: its name may not be in npm's form.
    return f"a {MANIFEST} that SDS can update: {refusal.value}"


def _lock(locked: GitHubAnswer[dict[str, str]]) -> Found:
    """Whether the lock file is there, and SDS can use it."""
    if locked.answer is not Read.THE_ANSWER or locked.value is None:
        return _unserved(locked, LOCK_FILE_ITEM, LOCK_FILE)
    return PASSED


def _full_versions(locked: GitHubAnswer[dict[str, str]]) -> Found:
    """Whether each version the lock file gives is a full one. One that gave none is `_lock`'s."""
    versions = locked.value or {}
    loose = [name for name, version in versions.items() if not is_a_full_version(version)]
    return lacks(f"a full version in {LOCK_FILE} for {listed(loose)}") if loose else PASSED


def _unserved(read: GitHubAnswer[object], item: str, path: str) -> Found:
    """A file that isn't there, or can't be used as it is, is missing; else it's unread."""
    if read.answer is Read.NOT_THERE:
        return lacks(item)
    return lacks(_usable(path, read.reason)) if read.unusable else couldnt_read(item, read)


def _usable(path: str, reason: str) -> str:
    return f"a {path} that SDS can read: {reason}"


NOT_LOCKED_ITEM: Final = _usable(LOCK_FILE, NO_ENTRY)


def _ran(ran: Ran) -> Found:
    if ran.answer is Answer.PASSED:
        return PASSED
    if ran.answer is Answer.COULDNT_CHECK:
        return Found(unread=Unread(PUSHED, ran.reason))
    return lacks(didnt_run_item(ran.didnt_run) if ran.didnt_run else NONE_RAN_ITEM)


def didnt_run_item(names: Iterable[str]) -> str:
    """What's missing for required checks that didn't run on the branch SDS pushed."""
    return (
        "required checks that run on the branches SDS pushes. These didn't run on the one it"
        f" pushed: {listed(names)}. {RUN_THEM}"
    )


def listed(names: Iterable[str]) -> str:
    """The first `MOST_NAMES` names, in order, and how many more there are."""
    ordered = sorted(names)
    more = len(ordered) - MOST_NAMES
    return ", ".join(ordered[:MOST_NAMES]) + (f", and {more} more" if more > 0 else "")
