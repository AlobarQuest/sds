"""A rollback as a call: what Watch and report asks the GitHub module, and what the module replies.

The ask holds the `work`, the `merged` commit, the commit `before` the merge, and the `branch` the
revert commit is written on, so it names what will be written before anything is sent (rule 25).
Which repository is the station's. The reply holds the same four, the rollback's `answer` by its
value, the revert `commit` its branch holds for done and already there, the revert commit's `tree`
for done, and the case's value as `why` for refused. A refusal for GitHub's own reason also holds
GitHub's message as `githubs_reason`, when the writer kept one. It never holds the rollback's reason
(rule 23). The same answer gives the same text.

`read_reply` is strict (rule 30): text of any other shape, GitHub's reason on any answer but a
refusal for GitHub's own reason, and a reply about another work or commit, raise `CouldntCheck`,
with a reason in fixed words that never repeats the reply.
"""

from typing import Final

from sds.checks.json_text import compact_text
from sds.modules.github._call_json import case_in, commit_in, githubs_reason_in, json_object
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.revert_answers import Revert, RevertAnswer, Why
from sds.modules.github.revert_writer import Rollback

WHAT: Final = "the rollback"
ASKED: Final = "the merged commit's revert written on its own branch"
COULDNT_REVERT: Final = "the GitHub module couldn't check the rollback"

ASK_KEYS: Final = frozenset({"work", "merged", "before", "branch"})
REPLY_KEYS: Final = ASK_KEYS | {"answer"}
WITH_COMMIT: Final = REPLY_KEYS | {"commit"}
WITH_TREE: Final = WITH_COMMIT | {"tree"}
WITH_WHY: Final = REPLY_KEYS | {"why"}
WITH_GITHUBS_REASON: Final = WITH_WHY | {"githubs_reason"}


def ask(rollback: Rollback) -> str:
    """The ask to write `rollback`'s revert commit on its branch."""
    return compact_text(_named(rollback))


def asked(text: str) -> Rollback:
    """The rollback an ask names, for the module that's asked. Anything but the shape `ask` writes
    is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the rollback's")
        return _rollback_in(body)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(rollback: Rollback, answer: RevertAnswer) -> str:
    """The reply's text for `rollback`. Anything but a rollback's answer is refused with
    `ValueError`."""
    if type(rollback) is not Rollback or type(answer) is not RevertAnswer:
        raise ValueError("a rollback's reply holds its rollback and a rollback's answer")
    written: dict[str, object] = _named(rollback) | {"answer": answer.answer.value}
    if answer.commit is not None:
        written["commit"] = answer.commit
    if answer.tree is not None:
        written["tree"] = answer.tree
    if answer.why is not None:
        written["why"] = answer.why.value
    if answer.githubs_reason is not None:
        written["githubs_reason"] = answer.githubs_reason
    return compact_text(written)


def read_reply(text: object, rollback: Rollback) -> RevertAnswer:
    """The rollback's answer in a reply's text, which is expected to be about `rollback`."""
    if type(rollback) is not Rollback:
        raise ValueError("a rollback's reply is read for a rollback")
    body = json_object(text, WHAT)
    said = body.get("answer")
    answer = next((each for each in Revert if each.value == said), None)
    if type(said) is not str or answer is None:
        raise CouldntCheck("the reply's answer isn't a rollback's answer")
    if set(body) not in _keys(answer):
        raise CouldntCheck("the reply's keys aren't the rollback's for its answer")
    try:
        named = _rollback_in(body)
    except ValueError:
        # Not swallowed: a work's id or a branch of the wrong shape, or one commit named twice, is
        # couldn't check, in fixed words.
        raise CouldntCheck("the reply's work, commits, and branch aren't a rollback's") from None
    if named != rollback:
        raise CouldntCheck("the reply is about a rollback that isn't the one asked")
    if answer is Revert.DONE:
        return RevertAnswer(
            ASKED, answer, commit_in(body, "commit", WHAT), tree=commit_in(body, "tree", WHAT)
        )
    if answer is Revert.ALREADY_THERE:
        return RevertAnswer(ASKED, answer, commit_in(body, "commit", WHAT))
    if answer is Revert.REFUSED:
        why = case_in(body["why"], Why, WHAT)
        githubs_reason = githubs_reason_in(body, githubs_own=why is Why.GITHUB)
        return RevertAnswer(ASKED, answer, why=why, reason=why.value, githubs_reason=githubs_reason)
    return RevertAnswer(ASKED, answer, reason=COULDNT_REVERT)


def _named(rollback: Rollback) -> dict[str, object]:
    return {
        "work": rollback.work,
        "merged": rollback.merged,
        "before": rollback.before,
        "branch": rollback.branch,
    }


def _rollback_in(body: dict[str, object]) -> Rollback:
    """The rollback `body` names. A work's id or a branch that isn't text raises `CouldntCheck`;
    one of the wrong shape, `ValueError`."""
    work, branch = body["work"], body["branch"]
    if type(work) is not str or type(branch) is not str:
        raise CouldntCheck("the work or the branch in the rollback isn't text")
    return Rollback(work, commit_in(body, "merged", WHAT), commit_in(body, "before", WHAT), branch)


def _keys(answer: Revert) -> tuple[frozenset[str], ...]:
    """The key sets a reply with `answer` may hold."""
    if answer is Revert.DONE:
        return (WITH_TREE,)
    if answer is Revert.ALREADY_THERE:
        return (WITH_COMMIT,)
    if answer is Revert.REFUSED:
        return (WITH_WHY, WITH_GITHUBS_REASON)
    return (REPLY_KEYS,)
