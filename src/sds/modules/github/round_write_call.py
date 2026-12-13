"""The round's write as a call: what Make asks the GitHub module, and what the module replies.

Make asks for a round to be written from its launch, in a module call to `MODULE`; `round_write`
does it. A call's ask and a reply's data are text, so each is a JSON object. The ask holds the
`work`, its `round`, the landlord's name for the round's `launch`, the `base` commit the launch was
started from, and the commit's `message`, and nothing else: no file's content and no credential.

The reply holds the ask's `work`, `round`, `launch`, and `base`, and never its `message`: the record
holds the message once, in the call's ask. Then the write's `answer` by its value, and only what
that answer gives: written and already there the round's `commit`, its `branch`, and its `files`,
sorted by path, each `{"path", "mode", "blob"}` or `{"path", "removed": true}`; unwritable the
`unwritable` paths, sorted, each `{"path", "kind"}`; refused the landlord's refusal or the writer's
case by its value as `why`, and, for GitHub's own, GitHub's message as `githubs_reason` when the
writer kept one, as `put_call` keeps it. A reply never holds a reason's text, a file's content, or
a symlink's target. The same answer gives the same text.

`read_reply` is strict (rule 30): text of any other shape, an answer's extra or missing key (a
`message` among them), a work, round, launch, base, or branch other than the ask's, a blob id or
commit that isn't a commit's shape, a mode that isn't a regular file's, paths unsorted or given
twice, a path the round writer doesn't take, and a commit that is the base raise `CouldntCheck`,
with a reason in fixed words that never repeats the reply. A couldn't check reply gives
`COULDNT_WRITE`.
"""

from collections.abc import Callable
from typing import Final, Protocol

from sds.checks.json_text import compact_text
from sds.identity_and_secrets.landlord_launch_read import Unwritable
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.named import named
from sds.modules.github import files_changed_call
from sds.modules.github._call_json import commit_in, githubs_reason_in, json_object
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_answers import Why
from sds.modules.github.branch_writer import Removed, round_branch
from sds.modules.github.round_write import (
    HOLDS_FILES,
    Kept,
    RoundAsk,
    RoundWrite,
    RoundWriteAnswer,
    WrittenBlob,
)

MODULE: Final = files_changed_call.MODULE
WHAT: Final = "the round's write"
COULDNT_WRITE: Final = "the GitHub module couldn't check the round's write"

ABOUT_KEYS: Final = frozenset({"work", "round", "launch", "base"})
ASK_KEYS: Final = ABOUT_KEYS | {"message"}
REPLY_KEYS: Final = ABOUT_KEYS | {"answer"}
WITH_FILES: Final = REPLY_KEYS | {"commit", "branch", "files"}
WITH_UNWRITABLE: Final = REPLY_KEYS | {"unwritable"}
WITH_WHY: Final = REPLY_KEYS | {"why"}
WITH_GITHUBS_REASON: Final = WITH_WHY | {"githubs_reason"}
BLOB_KEYS: Final = frozenset({"path", "mode", "blob"})
REMOVED_KEYS: Final = frozenset({"path", "removed"})
UNWRITABLE_KEYS: Final = frozenset({"path", "kind"})


class _HasPath(Protocol):
    @property
    def path(self) -> str: ...


def ask(asked: RoundAsk) -> str:
    """The ask to write the round `asked` names. Anything but a `RoundAsk` is refused with
    `ValueError`."""
    if type(asked) is not RoundAsk:
        raise ValueError("a round's write is asked with a `RoundAsk`")
    return compact_text(_ask_body(asked))


def asked(text: str) -> RoundAsk:
    """The round an ask names, for the module that's asked. Anything but the shape `ask` writes is
    refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the round's write's")
        return _ask_in(body)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(asked: RoundAsk, answer: RoundWriteAnswer) -> str:
    """The reply's text for the round's write `asked` names. Anything but a round's write's answer
    about that round is refused with `ValueError`."""
    if type(asked) is not RoundAsk or type(answer) is not RoundWriteAnswer:
        raise ValueError("a round's write's reply holds its ask and a round's write's answer")
    written = _about(asked) | {"answer": answer.answer.value}
    if answer.commit is not None:
        if answer.branch != round_branch(asked.work, asked.round) or answer.commit == asked.base:
            raise ValueError("a round's write's commit is a new one, on the round's branch")
        written |= {
            "commit": answer.commit,
            "branch": answer.branch,
            "files": [_file(each) for each in answer.files or ()],
        }
    if answer.unwritable is not None:
        written["unwritable"] = [
            {"path": each.path, "kind": each.kind} for each in answer.unwritable
        ]
    if answer.why is not None:
        written["why"] = answer.why.value
    if answer.githubs_reason is not None:
        written["githubs_reason"] = answer.githubs_reason
    return compact_text(written)


def read_reply(text: object, asked: RoundAsk) -> RoundWriteAnswer:
    """The round's write's answer in a reply's text, which is expected to be about `asked`."""
    if type(asked) is not RoundAsk:
        raise ValueError("a round's write's reply is read about a `RoundAsk`")
    body = json_object(text, WHAT)
    answer = named(RoundWrite, body.get("answer"))
    if answer is None:
        raise CouldntCheck("the reply's answer isn't a round's write's answer")
    if set(body) not in _keys(answer):
        raise CouldntCheck("the reply's keys aren't the round's write's for its answer")
    if _about_in(body) != _about(asked):
        raise CouldntCheck("the reply is about a round's write that wasn't asked")
    if answer in HOLDS_FILES:
        return _written(body, answer, asked)
    if answer is RoundWrite.UNWRITABLE:
        return _built(RoundWriteAnswer, answer, unwritable=_unwritable_in(body["unwritable"]))
    if answer is RoundWrite.REFUSED:
        why = _why_in(body["why"])
        githubs_reason = githubs_reason_in(body, githubs_own=why is Why.GITHUB)
        return RoundWriteAnswer(answer, why=why, githubs_reason=githubs_reason)
    if answer is RoundWrite.COULDNT_CHECK:
        return RoundWriteAnswer(answer, reason=COULDNT_WRITE)
    return RoundWriteAnswer(answer)


def _ask_body(asked: RoundAsk) -> dict[str, object]:
    return _about(asked) | {"message": asked.message}


def _about(asked: RoundAsk) -> dict[str, object]:
    """The round the ask is about, which its reply repeats: all of the ask but its message."""
    return {"work": asked.work, "round": asked.round, "launch": asked.launch, "base": asked.base}


def _about_in(body: dict[str, object]) -> dict[str, object]:
    """The round a reply is about, each value of its type."""
    return {
        "work": _text(body["work"]),
        "round": _whole(body["round"]),
        "launch": _text(body["launch"]),
        "base": _text(body["base"]),
    }


def _ask_in(body: dict[str, object]) -> RoundAsk:
    return _built(
        RoundAsk,
        _text(body["work"]),
        _whole(body["round"]),
        _text(body["launch"]),
        _text(body["base"]),
        _text(body["message"]),
    )


def _keys(answer: RoundWrite) -> tuple[frozenset[str], ...]:
    """The key sets a reply with `answer` may hold."""
    if answer in HOLDS_FILES:
        return (WITH_FILES,)
    if answer is RoundWrite.UNWRITABLE:
        return (WITH_UNWRITABLE,)
    if answer is RoundWrite.REFUSED:
        return (WITH_WHY, WITH_GITHUBS_REASON)
    return (REPLY_KEYS,)


def _written(body: dict[str, object], answer: RoundWrite, asked: RoundAsk) -> RoundWriteAnswer:
    commit = commit_in(body, "commit", WHAT)
    if commit == asked.base:
        raise CouldntCheck("the reply's commit is the base, not a new one")
    if body["branch"] != round_branch(asked.work, asked.round):
        raise CouldntCheck("the reply's branch isn't the round's")
    files = _listed(body["files"], _kept_in)
    return _built(RoundWriteAnswer, answer, commit=commit, branch=body["branch"], files=files)


def _kept_in(entry: dict[str, object]) -> Kept:
    if set(entry) == REMOVED_KEYS and entry["removed"] is True:
        return _built(Removed, entry["path"])
    if set(entry) == BLOB_KEYS:
        return _built(WrittenBlob, entry["path"], entry["mode"], entry["blob"])
    raise CouldntCheck("an entry in the reply's files isn't a file written or removed")


def _unwritable_in(listed: object) -> tuple[Unwritable, ...]:
    def each(entry: dict[str, object]) -> Unwritable:
        if set(entry) != UNWRITABLE_KEYS:
            raise CouldntCheck("an unwritable path in the reply isn't a path and its kind")
        return _built(Unwritable, entry["path"], entry["kind"])

    return _listed(listed, each)


def _listed[T: _HasPath](listed: object, read: Callable[[dict[str, object]], T]) -> tuple[T, ...]:
    """The entries of a reply's list, each an object, sorted by path, each path once."""
    if type(listed) is not list or not listed:
        raise CouldntCheck("the reply's files or paths aren't a list of one or more")
    if any(type(entry) is not dict for entry in listed):
        raise CouldntCheck("an entry in the reply's files or paths isn't an object")
    read_out = tuple(read(entry) for entry in listed)
    paths = [entry.path for entry in read_out]
    if paths != sorted(set(paths)):
        raise CouldntCheck("the reply's paths aren't sorted, each once")
    return read_out


def _why_in(said: object) -> Refusal | Why:
    """The landlord's refusal or the round writer's case whose value `said` is."""
    for cases in (Refusal, Why):
        case = named(cases, said)
        if case is not None:
            return case
    raise CouldntCheck("the reply's case isn't one the round's write gives when it's refused")


def _built[T](kind: Callable[..., T], *values: object, **named_values: object) -> T:
    """`kind` built from what a reply gave. Its own check refusing a value is couldn't check."""
    try:
        return kind(*values, **named_values)
    except ValueError:
        # Not swallowed: a value of another shape is couldn't check, in fixed words, since the
        # error's text can repeat the reply.
        raise CouldntCheck(f"a value in {WHAT} isn't of its shape") from None


def _file(kept: Kept) -> dict[str, object]:
    if isinstance(kept, Removed):
        return {"path": kept.path, "removed": True}
    return {"path": kept.path, "mode": kept.mode, "blob": kept.blob}


def _text(value: object) -> str:
    if type(value) is not str:
        raise CouldntCheck(f"a work, launch, base, or message in {WHAT} isn't text")
    return value


def _whole(value: object) -> int:
    if type(value) is not int:
        raise CouldntCheck(f"the round in {WHAT} isn't a whole number")
    return value
