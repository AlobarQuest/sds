"""The same-change comparison as a call: what's asked of the GitHub module, and what it replies.

The ask names two rounds, the round the client accepted and the rebuilt round, each by its base and
its candidate's commit, in a module call to `files_changed_call.MODULE`. The module reads each
round's line-by-line changes with the reader's `lines_changed`, and each round's file modes at its
candidate commit, for every file either round changed, with the reader's `file_modes`; then it
compares the two rounds with `same_change.compare`. A call's ask and a reply's data are text, so
each is a JSON object. The ask holds the four commits. The reply holds the four commits and the
comparison's `answer` by its value, and nothing else: no path, no line, no mode, and no count of
any of them, since a patch line can hold anything a member's code holds, and a reply's data goes
into the record (rule 23).

`read_reply` is strict. Text of any other shape, commits other than the ask's, and an answer it
doesn't know are each couldn't check, with a reason in fixed words that never repeats the reply
(rule 30). A reply of couldn't check holds no reason, so none of GitHub's words reaches the record
through it.
"""

from dataclasses import astuple, dataclass, fields
from typing import Final

from sds.checks.json_text import compact_text
from sds.modules.github._call_json import commit_in, json_object
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.repository import a_commit
from sds.modules.github.same_change import Compared, SameChange

WHAT: Final = "the same-change comparison"
COULDNT_READ: Final = "the GitHub module couldn't check whether the change is the same"


@dataclass(frozen=True)
class Rounds:
    """The round the client accepted and the rebuilt round, each by its base and commit.

    Anything but four commits, and two rounds of the same base and commit, is refused with
    `ValueError`.
    """

    accepted_base: str
    accepted_commit: str
    rebuilt_base: str
    rebuilt_commit: str

    def __post_init__(self) -> None:
        for commit in astuple(self):
            a_commit(commit)
        if (self.accepted_base, self.accepted_commit) == (self.rebuilt_base, self.rebuilt_commit):
            raise ValueError("the two rounds are the same base and commit")


ASK_KEYS: Final = frozenset(each.name for each in fields(Rounds))
REPLY_KEYS: Final = ASK_KEYS | {"answer"}


def ask(rounds: Rounds) -> str:
    """The ask for whether `rounds`' rebuilt round has the same change as its accepted round."""
    return compact_text(_commits(rounds))


def asked(text: str) -> Rounds:
    """The rounds an ask names, for the module that's asked. Anything but the shape `ask` writes is
    refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the same-change comparison's")
        return _rounds(body)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(rounds: Rounds, compared: SameChange) -> str:
    """The reply's text for `rounds` compared. A couldn't check's reason isn't written."""
    return compact_text(_commits(rounds) | {"answer": compared.answer.value})


def read_reply(text: object, rounds: Rounds) -> SameChange:
    """The comparison in a reply's text, which is expected to be for `rounds`."""
    try:
        return SameChange(_answer_in(text, rounds))
    except CouldntCheck as refused:
        # Not swallowed: a reply that can't be trusted is couldn't check, with this fixed reason.
        return SameChange(Compared.COULDNT_CHECK, str(refused))


def _answer_in(text: object, rounds: Rounds) -> Compared:
    body = json_object(text, WHAT)
    if set(body) != REPLY_KEYS:
        raise CouldntCheck("the reply's keys aren't the same-change comparison's")
    said = body["answer"]
    compared = next((each for each in Compared if each.value == said), None)
    if type(said) is not str or compared is None:
        raise CouldntCheck("the reply's answer isn't a comparison's answer")
    if _rounds({key: body[key] for key in ASK_KEYS}) != rounds:
        raise CouldntCheck("the reply is for rounds other than the ones asked about")
    if compared is Compared.COULDNT_CHECK:
        raise CouldntCheck(COULDNT_READ)
    return compared


def _commits(rounds: Rounds) -> dict[str, object]:
    return {each.name: getattr(rounds, each.name) for each in fields(Rounds)}


def _rounds(body: dict[str, object]) -> Rounds:
    commits = {key: commit_in(body, key, WHAT) for key in ASK_KEYS}
    try:
        return Rounds(**commits)
    except ValueError:
        # Not swallowed: two rounds of one base and commit are couldn't check, with this reason.
        raise CouldntCheck("the two rounds are the same base and commit") from None
