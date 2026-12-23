"""The member's own checks as a call: whether the checks its default branch requires passed on a
candidate's commit (rule 10), what Verify asks the GitHub module, and what the module replies.

The ask holds `checks_at`, the candidate's commit, and nothing else: the station's repository is
the member's, and `read` asks GitHub for the default branch's name, then for the checks that
branch's protection requires, never the candidate's (rule 34). Then each check's latest runs at that
exact commit (rule 27). The answer is one of three (build quality 2):

- passed: every required check completed, with success;
- failed: a required check completed with a conclusion that says it ran and didn't succeed, or a
  run of it came from an app other than the one the branch's rule names; `failed` names which, and
  failed outranks couldn't check, since a failed check is never passed over (D-110);
- couldn't check: a check not yet completed, with no run at the commit, or that completed
  `skipped` or `neutral`, since it didn't run (build quality 2); a read that failed or didn't match
  its contract (rule 30); or no required check at all, since a member with no check gives SDS
  nothing to show that what worked still works.

A call's ask and a reply's data are text, so each is a JSON object. The reply holds `checks_at`
and the `answer` by its value; for passed and failed, `required` and `failed`, each sorted, so the
same read gives the same text. A reply of couldn't check holds its `reason` only when it's one of
the read's own fixed reasons (`TOLD`), so none of GitHub's words reaches the record through it
(rule 23); and GitHub's HTTP status as `status`, where GitHub answered with one, so an alert can
say it. `read_reply` is strict: text of any other shape, a reason that isn't one of `TOLD`, and a
reply about another commit, are couldn't check, with a reason in fixed words that never repeats the
reply (rule 30), and so is a status that isn't an HTTP status. The module's own couldn't check is
read with its told reason, or `COULDNT_READ` for a reply with none, and its status; `ITS_OWN` holds
each reason.
"""

from dataclasses import dataclass
from typing import Final

from sds.checks.json_text import compact_text
from sds.checks.result import Answer
from sds.modules.github._call_json import STATUS, commit_in, json_object, status_in, status_said
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read, is_http_status
from sds.modules.github.branch_ruleset import RequiredCheck
from sds.modules.github.reader import CheckRun, GitHubReader
from sds.modules.github.repository import a_check_name, a_commit

WHAT: Final = "the member's checks read"
COULDNT_READ: Final = "the GitHub module couldn't check the member's checks"
NO_CHECKS: Final = "the default branch requires no check"
NOT_DONE: Final = "a required check hasn't completed at the commit"
NOT_READ: Final = "a required check's runs at the commit couldn't be read"
NOT_RUN: Final = "a required check completed without running at the commit"
WRONG_NAMES: Final = "the reply's checks don't agree with its answer"
# GitHub's conclusion for a check run that passed, once its status is completed.
COMPLETED: Final = "completed"
SUCCESS: Final = "success"
# GitHub's conclusions for a check run that completed without running.
DIDNT_RUN: Final = frozenset({"skipped", "neutral"})
# How many pages of a check's runs at one commit are read before it's couldn't check.
PAGE_LIMIT: Final = 10

# The reasons a reply of couldn't check may tell, and every reason of the module's own couldn't
# check as `read_reply` gives it.
TOLD: Final = frozenset({NO_CHECKS, NOT_DONE, NOT_READ, NOT_RUN})
ITS_OWN: Final = TOLD | {COULDNT_READ}

ASK_KEYS: Final = frozenset({"checks_at"})
REPLY_KEYS: Final = frozenset({"checks_at", "answer"})
WITH_REASON: Final = REPLY_KEYS | {"reason"}
COULDNT_CHECK_KEYS: Final = (
    REPLY_KEYS,
    WITH_REASON,
    REPLY_KEYS | {STATUS},
    WITH_REASON | {STATUS},
)
WITH_CHECKS: Final = REPLY_KEYS | {"required", "failed"}


@dataclass(frozen=True)
class MemberChecks:
    """The checks read's answer. Passed and failed name every required check, and failed names
    those that failed; couldn't check names none, says why, and holds GitHub's HTTP status where
    GitHub answered with one."""

    answer: Answer
    required: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()
    reason: str = ""
    status: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Answer):
            raise ValueError("the member's checks answer passed, failed, or couldn't check")
        if self.status is not None and not is_http_status(self.status):
            raise ValueError("GitHub's status is an HTTP status")
        if self.answer is Answer.COULDNT_CHECK:
            if self.required or self.failed or not self.reason.strip():
                raise ValueError("couldn't check names no check, and says why")
            return
        if (
            self.reason
            or self.status is not None
            or not self.required
            or not set(self.failed) <= set(self.required)
        ):
            raise ValueError("passed and failed name the required checks, and no reason or status")
        if (self.answer is Answer.FAILED) is not bool(self.failed):
            raise ValueError("only failed names checks that failed, and it always does")


def read(reader: GitHubReader, commit: str) -> MemberChecks:
    """How the checks the default branch requires stand at `commit`, read through `reader`."""
    a_commit(commit)
    branch = reader.default_branch()
    if branch.answer is not Read.THE_ANSWER or branch.value is None:
        return _unread(branch, branch.reason)
    required = reader.required_checks(branch.value)
    if required.answer is not Read.THE_ANSWER or required.value is None:
        return _unread(required, required.reason)
    if not required.value:
        return MemberChecks(Answer.COULDNT_CHECK, reason=NO_CHECKS)
    names = tuple(check.name for check in required.value)
    failed: list[str] = []
    unsettled: list[MemberChecks] = []
    for check in required.value:
        stands = _stands(check, reader.check_run(commit, check.name, page_limit=PAGE_LIMIT))
        if stands is Answer.FAILED:
            failed.append(check.name)
        elif isinstance(stands, MemberChecks):
            unsettled.append(stands)
    if failed:
        return MemberChecks(Answer.FAILED, names, tuple(failed))
    if unsettled:
        return min(unsettled, key=_said_first)
    return MemberChecks(Answer.PASSED, names)


def _said_first(unsettled: MemberChecks) -> tuple[bool, bool]:
    """A check whose runs couldn't be read before one that hasn't run, and of those, one GitHub
    gave a status for, so the reason an alert says is the most telling."""
    return unsettled.reason != NOT_READ, unsettled.status is None


def _unread(read: GitHubAnswer[object], reason: str) -> MemberChecks:
    """Couldn't check for `reason`, with GitHub's status for `read` where it has one."""
    return MemberChecks(Answer.COULDNT_CHECK, reason=reason, status=read.status)


def _stands(check: RequiredCheck, run: GitHubAnswer[CheckRun]) -> Answer | MemberChecks:
    """Passed or failed for one required check's runs, or its couldn't check, which says why."""
    if run.answer is Read.COULDNT_CHECK:
        return _unread(run, NOT_READ)
    if run.value is None:
        return MemberChecks(Answer.COULDNT_CHECK, reason=NOT_DONE)
    if check.app_id is not None and run.value.apps != {check.app_id}:
        return Answer.FAILED
    if run.value.status != COMPLETED:
        return MemberChecks(Answer.COULDNT_CHECK, reason=NOT_DONE)
    if run.value.conclusion in DIDNT_RUN:
        return MemberChecks(Answer.COULDNT_CHECK, reason=NOT_RUN)
    return Answer.PASSED if run.value.conclusion == SUCCESS else Answer.FAILED


def ask(commit: str) -> str:
    """The ask for the member's checks at `commit`. Anything but a commit is refused with
    `ValueError`."""
    return compact_text({"checks_at": a_commit(commit)})


def asked(text: str) -> str:
    """The commit an ask names, for the module that's asked. Anything but the shape `ask` writes is
    refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the member's checks read's")
        return commit_in(body, "checks_at", WHAT)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(commit: str, checks: MemberChecks) -> str:
    """The reply's text for the member's checks at `commit`."""
    body: dict[str, object] = {"checks_at": a_commit(commit), "answer": checks.answer.value}
    if checks.answer is Answer.COULDNT_CHECK:
        told = {"reason": checks.reason} if checks.reason in TOLD else {}
        return compact_text(body | told | status_said(checks.status))
    return compact_text(
        body | {"required": sorted(checks.required), "failed": sorted(checks.failed)}
    )


def read_reply(text: object, commit: str) -> MemberChecks:
    """The member's checks in a reply's text, which is expected to be about `commit`."""
    a_commit(commit)
    try:
        return _checks_in(text, commit)
    except (CouldntCheck, ValueError) as refused:
        # Not swallowed: a reply that can't be read is couldn't check, with a fixed reason. A
        # `ValueError` is `MemberChecks` refusing names that don't agree with the answer.
        reason = str(refused) if isinstance(refused, CouldntCheck) else WRONG_NAMES
        return MemberChecks(Answer.COULDNT_CHECK, reason=reason)


def _checks_in(text: object, commit: str) -> MemberChecks:
    body = json_object(text, WHAT)
    said = body.get("answer")
    answer = next((each for each in Answer if each.value == said), None)
    if type(said) is not str or answer is None:
        raise CouldntCheck("the reply's answer isn't a check's answer")
    keys = COULDNT_CHECK_KEYS if answer is Answer.COULDNT_CHECK else (WITH_CHECKS,)
    if set(body) not in keys:
        raise CouldntCheck("the reply's keys aren't the member's checks read's for its answer")
    if commit_in(body, "checks_at", WHAT) != commit:
        raise CouldntCheck("the reply is about a commit that isn't the candidate's")
    if answer is Answer.COULDNT_CHECK:
        return MemberChecks(answer, reason=_told(body), status=status_in(body))
    return MemberChecks(answer, _names(body["required"]), _names(body["failed"]))


def _told(body: dict[str, object]) -> str:
    """The reason a reply of couldn't check tells, or `COULDNT_READ` when it tells none."""
    if "reason" not in body:
        return COULDNT_READ
    told = body["reason"]
    if type(told) is not str or told not in TOLD:
        raise CouldntCheck("the reply's reason isn't one the member's checks read tells")
    return told


def _names(listed: object) -> tuple[str, ...]:
    if type(listed) is not list:
        raise CouldntCheck("the reply's checks aren't a list")
    try:
        names = tuple(a_check_name(name) for name in listed)
    except ValueError:
        # Not swallowed: a name of another shape is couldn't check, with this fixed reason.
        raise CouldntCheck("a check in the reply isn't a check's name") from None
    if len(set(names)) != len(names):
        raise CouldntCheck("the reply names a check twice")
    return names
