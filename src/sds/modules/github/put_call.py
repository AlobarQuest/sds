"""The write as a call: what Release asks the GitHub module, and what the module replies.

Release asks for the candidate's commit to be put onto the member's default branch, if the branch is
still at the commit Verify saw, in a module call to `files_changed_call.MODULE`. A call's ask and a
reply's data are text, so each is a JSON object. The ask holds the `candidate` and the `verified`
commit, and nothing else: which repository is the station's. The reply holds the same two, the
write's `answer` by its value, the `commit` the default branch holds for done and already there,
and the case's value as `why` for refused. The same answer gives the same text.

A reply never holds a write's reason, so none of GitHub's words reaches the record through it
(rules 23 and 30). `read_reply` gives each answer back with a reason in SDS's own words: a
refusal's case, or a fixed couldn't check. It's strict: text of any other shape, and a candidate or
verified commit other than the ones Release expects, raise `CouldntCheck`, with a reason in fixed
words that never repeats the reply.
"""

from typing import Final

from sds.modules.github._call_json import commit_in, json_object, text_of
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.repository import a_commit
from sds.modules.github.write_answers import Put, PutAnswer, Why

WHAT: Final = "the write"
ASKED: Final = "the candidate put on the default branch"
COULDNT_PUT: Final = "the GitHub module couldn't check the write"

ASK_KEYS: Final = frozenset({"candidate", "verified"})
REPLY_KEYS: Final = ASK_KEYS | {"answer"}
WITH_COMMIT: Final = REPLY_KEYS | {"commit"}
WITH_WHY: Final = REPLY_KEYS | {"why"}
HOLDS_A_COMMIT: Final = frozenset({Put.DONE, Put.ALREADY_THERE})


def ask(candidate: str, verified: str) -> str:
    """The ask to put `candidate` on the default branch while it's at `verified`. Anything but two
    commits is refused with `ValueError`."""
    return text_of({"candidate": a_commit(candidate), "verified": a_commit(verified)})


def asked(text: str) -> tuple[str, str]:
    """The candidate and verified commit an ask names, for the module that's asked. Anything but
    the shape `ask` writes is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the write's")
        return commit_in(body, "candidate", WHAT), commit_in(body, "verified", WHAT)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(candidate: str, verified: str, answer: PutAnswer) -> str:
    """The reply's text for the write of `candidate` at `verified`. Anything but a write's answer
    is refused with `ValueError`."""
    if type(answer) is not PutAnswer:
        raise ValueError("a write's reply holds a write's answer")
    written: dict[str, object] = {
        "candidate": a_commit(candidate),
        "verified": a_commit(verified),
        "answer": answer.answer.value,
    }
    if answer.commit is not None:
        written["commit"] = answer.commit
    if answer.why is not None:
        written["why"] = answer.why.value
    return text_of(written)


def read_reply(text: object, candidate: str, verified: str) -> PutAnswer:
    """The write's answer in a reply's text, which is expected to be about `candidate` and
    `verified`."""
    a_commit(candidate)
    a_commit(verified)
    body = json_object(text, WHAT)
    said = body.get("answer")
    put = next((each for each in Put if each.value == said), None)
    if type(said) is not str or put is None:
        raise CouldntCheck("the reply's answer isn't a write's answer")
    if set(body) != _keys(put):
        raise CouldntCheck("the reply's keys aren't the write's for its answer")
    named = (commit_in(body, "candidate", WHAT), commit_in(body, "verified", WHAT))
    if named != (candidate, verified):
        raise CouldntCheck("the reply is about a candidate or verified commit that isn't Release's")
    if put in HOLDS_A_COMMIT:
        return PutAnswer(ASKED, put, commit_in(body, "commit", WHAT))
    if put is Put.REFUSED:
        why = _why(body["why"])
        return PutAnswer(ASKED, put, why=why, reason=why.value)
    return PutAnswer(ASKED, put, reason=COULDNT_PUT)


def _keys(put: Put) -> frozenset[str]:
    if put in HOLDS_A_COMMIT:
        return WITH_COMMIT
    if put is Put.REFUSED:
        return WITH_WHY
    return REPLY_KEYS


def _why(said: object) -> Why:
    why = next((each for each in Why if each.value == said), None)
    if type(said) is not str or why is None:
        raise CouldntCheck("the reply's case isn't one a refused write gives")
    return why
