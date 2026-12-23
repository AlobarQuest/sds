"""Which checks run on a branch SDS pushes (rules 21, 25, and 35), for onboarding.

It pushes one branch at the commit it's given, waits for that branch's check runs up to a time
limit, and deletes the branch, only while its head is still that commit. It says what it pushes and
what it deletes before it does either, and says so when the branch is left. A second run finds the
first one's branch, if it's still there, and deletes it.

A check run counts only when it ran for that branch, since the commit already holds the default
branch's, and only since this push: the runs an earlier push of the same branch got are read before
it, and don't count. A branch that was already there was left by a run cut short, so its runs do.

A required check ran when each of its runs for the branch, by the app the rule names, completed, and
one succeeded, failed, or timed out. Passed says each required check ran. At the time limit, failed
names those that didn't, or none of them when no check ran at all. Couldn't check says that a run
was still going; that one ended some other way than by running or skipping, such as cancelled; that
an app that can report once for a commit had already reported on it; or that a read didn't work. A
check that didn't run outranks the last three.

The Warden's stop is asked before the first read, before the push, and before the delete. While it
isn't clear, nothing is pushed, and a branch already pushed is left.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, NoReturn

from sds.checks.result import Answer
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_answers import BranchAnswer, BranchWrite, Why
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import GitHubBranchDeleter, asked_to_delete
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.branch_writer import onboarding_branch
from sds.modules.github.member_checks_call import DIDNT_RUN
from sds.modules.github.onboarding_brancher import GitHubOnboardingBrancher, asked_to_push
from sds.modules.github.reader import COMPLETED, BranchRuns, CheckRun, GitHubReader
from sds.modules.github.repository import Repository

# How long the branch's checks are waited for, and how often they're read, in seconds. The limit is
# well inside the hour a GitHub token lasts.
TIME_LIMIT: Final = 1800.0
READ_EVERY: Final = 15.0
PAGE_LIMIT: Final = 10

# GitHub's conclusions for a run that did its work. One that skipped it is in `DIDNT_RUN`. Any
# other, such as `cancelled` or `action_required`, can end a run that never started.
DID_ITS_WORK: Final = frozenset({"success", "failure", "timed_out"})

STOPPED: Final = "the Warden's stop isn't clear, so SDS pushed no branch"
STILL_GOING: Final = "a check on the branch SDS pushed was still going at the time limit"
UNCLEAR: Final = "a check on the branch SDS pushed was cancelled, or ended before it did its work"
REPORTS_ONCE: Final = (
    "a check's app had already reported on this commit, and may report on a commit only once"
)
LEFT: Final = "the branch is left"


@dataclass(frozen=True)
class Ran:
    """Whether the required checks ran on the branch. Failed names those that didn't, or none when
    no check ran at all. Couldn't check says why."""

    answer: Answer
    didnt_run: tuple[str, ...] = ()
    reason: str = ""

    def __post_init__(self) -> None:
        if type(self.answer) is not Answer:
            raise ValueError("whether the checks ran is passed, failed, or couldn't check")
        if self.didnt_run and self.answer is not Answer.FAILED:
            raise ValueError("only failed names checks that didn't run")
        if (self.answer is Answer.COULDNT_CHECK) is not bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason, and only it does")

    def __bool__(self) -> NoReturn:
        raise TypeError("whether the checks ran has three answers; compare its `answer` with `is`")


@dataclass(frozen=True, kw_only=True)
class PushedChecks:
    """`may_act` is whether the Warden's stop is clear. `says` takes each line of what it does.
    `clock` gives seconds that only go up."""

    repository: Repository
    brancher: GitHubOnboardingBrancher
    reader: GitHubReader
    deleter: GitHubBranchDeleter
    may_act: Callable[[], bool]
    says: Callable[[str], None]
    sleep: Callable[[float], None]
    clock: Callable[[], float]

    def ran(self, commit: str, required: tuple[RequiredCheck, ...]) -> Ran:
        """Whether each of the `required` checks runs on a branch SDS pushes at `commit`."""
        branch = onboarding_branch(self.repository, commit)
        if not self.may_act():
            return Ran(Answer.COULDNT_CHECK, reason=STOPPED)
        before = self.reader.runs_on_branch(commit, branch, page_limit=PAGE_LIMIT)
        if before.answer is not Read.THE_ANSWER or before.value is None:
            return _unread(before)
        if not self.may_act():
            return Ran(Answer.COULDNT_CHECK, reason=STOPPED)
        asked = asked_to_push(branch, commit)
        self.says(asked)
        pushed = self.brancher.push(commit)
        if pushed.answer is BranchWrite.REFUSED:
            if pushed.why is Why.TAKEN:
                self.says(f"didn't {asked}: its head is another commit, so {LEFT}")
            return _not_pushed(pushed)
        try:
            if pushed.answer is BranchWrite.COULDNT_CHECK:
                return _not_pushed(pushed)
            earlier = before.value.suites if pushed.answer is BranchWrite.DONE else frozenset()
            return self._waited(commit, branch, required, earlier)
        finally:
            self._delete(branch, commit)

    def _waited(
        self,
        commit: str,
        branch: str,
        required: tuple[RequiredCheck, ...],
        earlier: frozenset[int],
    ) -> Ran:
        ends = self.clock() + TIME_LIMIT
        while True:
            read = self.reader.runs_on_branch(
                commit, branch, page_limit=PAGE_LIMIT, besides=earlier
            )
            found = _judged(read, required)
            left = ends - self.clock()
            if found.answer is Answer.PASSED or left <= 0:
                return found
            self.sleep(min(READ_EVERY, left))

    def _delete(self, branch: str, commit: str) -> None:
        asked = asked_to_delete(branch, commit)
        if not self.may_act():
            self.says(f"didn't {asked}: the Warden's stop isn't clear, so {LEFT}")
            return
        self.says(asked)
        deleted = self.deleter.delete_branch(branch, commit)
        if deleted.answer is BranchDelete.LEFT:
            self.says(f"didn't {asked}: its head is another commit, so {LEFT}")
        if deleted.answer is BranchDelete.COULDNT_CHECK:
            self.says(f"couldn't check whether it did {asked}: {deleted.reason}")


def _not_pushed(pushed: BranchAnswer) -> Ran:
    return Ran(Answer.COULDNT_CHECK, reason=f"SDS couldn't push a branch: {pushed.reason}")


def _unread(read: GitHubAnswer[BranchRuns]) -> Ran:
    return Ran(Answer.COULDNT_CHECK, reason=read.reason or read.answer.value)


def _judged(read: GitHubAnswer[BranchRuns], required: tuple[RequiredCheck, ...]) -> Ran:
    if read.answer is not Read.THE_ANSWER or read.value is None:
        return _unread(read)
    found = read.value
    lacking = [each for each in required if not _ran(_runs_of(each, found.runs))]
    if found.runs and not lacking:
        return Ran(Answer.PASSED)
    if found.starting or any(run.status != COMPLETED for run in found.runs):
        return Ran(Answer.COULDNT_CHECK, reason=STILL_GOING)
    unclear = [each for each in lacking if _is_unclear(_runs_of(each, found.runs))]
    once = [each for each in lacking if _runs_of(each, found.elsewhere)]
    didnt_run = [each.name for each in lacking if each not in unclear and each not in once]
    if didnt_run or not lacking:
        return Ran(Answer.FAILED, tuple(dict.fromkeys(didnt_run)) if found.runs else ())
    return Ran(Answer.COULDNT_CHECK, reason=UNCLEAR if unclear else REPORTS_ONCE)


def _runs_of(check: RequiredCheck, runs: tuple[CheckRun, ...]) -> list[CheckRun]:
    """The runs that are `check`'s: by its name, and by its app where the rule names one."""
    return [
        run
        for run in runs
        if run.name == check.name and (check.app_id is None or run.apps == {check.app_id})
    ]


def _ran(runs: list[CheckRun]) -> bool:
    completed = all(run.status == COMPLETED for run in runs)
    return completed and any(run.conclusion in DID_ITS_WORK for run in runs)


def _is_unclear(runs: list[CheckRun]) -> bool:
    return any(run.conclusion not in DIDNT_RUN for run in runs)
