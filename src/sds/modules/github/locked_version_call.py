"""The locked version read as a call: what Verify asks the GitHub module, and what it replies.

Verify asks for the version npm's lock file locks for one direct dependency at a candidate's base
and at its commit, in a module call to `files_changed_call.MODULE`. A call's ask and a reply's data
are text, so each is a JSON object. The ask holds the dependency's `name`, the `base`, and the
`commit`. The reply holds those three, and `at_base` and `at_commit`: each the read's `answer` by
its value and, only when that answer is the answer, its `version`. The same reads give the same
text. Neither side's version is parsed or compared here; that's Verify's.

`read_reply` gives each commit's read on its own, so Verify can tell which side is not there or
couldn't check. It's strict: text of any other shape, and a name, base, or commit other than the
ones Verify expects, make both sides couldn't check, with a reason in fixed words that never
repeats the reply (rules 23 and 30). A side of couldn't check holds no reason, so none of GitHub's
words reaches the record through it.
"""

from typing import Final

from sds.checks.json_text import compact_text
from sds.modules.github._call_json import commit_in, json_object
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.reader import a_dependency_name
from sds.modules.github.repository import a_commit

WHAT: Final = "the locked version read"
ASKED_AT_BASE: Final = "the dependency's locked version at the candidate's base"
ASKED_AT_COMMIT: Final = "the dependency's locked version at the candidate's commit"
COULDNT_READ: Final = "the GitHub module couldn't check the locked version read"

ASK_KEYS: Final = frozenset({"name", "base", "commit"})
SIDES: Final = {"at_base": ASKED_AT_BASE, "at_commit": ASKED_AT_COMMIT}
REPLY_KEYS: Final = ASK_KEYS | set(SIDES)
SIDE_KEYS: Final = frozenset({"answer"})
WITH_VERSION: Final = SIDE_KEYS | {"version"}

type Reads = tuple[GitHubAnswer[str], GitHubAnswer[str]]


def ask(name: str, base: str, commit: str) -> str:
    """The ask for `name`'s locked version at `base` and at `commit`. Anything but a dependency's
    name in npm's form and two commits is refused with `ValueError`."""
    return compact_text(_asking(name, base, commit))


def asked(text: str) -> tuple[str, str, str]:
    """The name, base, and commit an ask names, for the module that's asked. Anything but the shape
    `ask` writes is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the locked version read's")
        return _name(body), commit_in(body, "base", WHAT), commit_in(body, "commit", WHAT)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(
    name: str, base: str, commit: str, at_base: GitHubAnswer[str], at_commit: GitHubAnswer[str]
) -> str:
    """The reply's text for `name`'s reads at `base` and at `commit`. A version that's blank or
    isn't text is refused with `ValueError`."""
    sides = {"at_base": _side(at_base), "at_commit": _side(at_commit)}
    return compact_text(_asking(name, base, commit) | sides)


def read_reply(text: object, name: str, base: str, commit: str) -> Reads:
    """The base's read and the commit's read in a reply's text, which is expected to be for `name`
    at `base` and `commit`."""
    _asking(name, base, commit)
    try:
        body = json_object(text, WHAT)
        if set(body) != REPLY_KEYS:
            raise CouldntCheck("the reply's keys aren't the locked version read's")
        named = (_name(body), commit_in(body, "base", WHAT), commit_in(body, "commit", WHAT))
        if named != (name, base, commit):
            raise CouldntCheck("the reply is for a dependency, base, or commit not asked for")
        return _read(body, "at_base"), _read(body, "at_commit")
    except CouldntCheck as refused:
        # Not swallowed: a reply that can't be read is couldn't check on both sides, with this
        # fixed reason.
        return (
            GitHubAnswer(ASKED_AT_BASE, Read.COULDNT_CHECK, reason=str(refused)),
            GitHubAnswer(ASKED_AT_COMMIT, Read.COULDNT_CHECK, reason=str(refused)),
        )


def _asking(name: str, base: str, commit: str) -> dict[str, object]:
    return {"name": a_dependency_name(name), "base": a_commit(base), "commit": a_commit(commit)}


def _side(read: GitHubAnswer[str]) -> dict[str, object]:
    if read.answer is not Read.THE_ANSWER:
        return {"answer": read.answer.value}
    if type(read.value) is not str or not read.value.strip():
        raise ValueError("a version in the locked version read is blank or isn't text")
    return {"answer": read.answer.value, "version": read.value}


def _read(body: dict[str, object], key: str) -> GitHubAnswer[str]:
    """One side's read. Its fixed reasons name the side, never what it holds."""
    side = body[key]
    if type(side) is not dict:
        raise CouldntCheck(f"the reply's {key} isn't a JSON object")
    said = side.get("answer")
    read = next((each for each in Read if each.value == said), None)
    if type(said) is not str or read is None:
        raise CouldntCheck(f"the reply's {key} answer isn't a read's answer")
    if set(side) != (WITH_VERSION if read is Read.THE_ANSWER else SIDE_KEYS):
        raise CouldntCheck(f"the reply's {key} keys aren't the locked version read's")
    if read is Read.COULDNT_CHECK:
        return GitHubAnswer(SIDES[key], read, reason=COULDNT_READ)
    if read is Read.NOT_THERE:
        return GitHubAnswer(SIDES[key], read)
    version = side["version"]
    if type(version) is not str or not version.strip():
        raise CouldntCheck(f"the reply's {key} version is blank or isn't text")
    return GitHubAnswer(SIDES[key], read, version)


def _name(body: dict[str, object]) -> str:
    try:
        return a_dependency_name(body["name"])
    except ValueError:
        # Not swallowed: a name that isn't npm's form is couldn't check, with this fixed reason.
        raise CouldntCheck("the name in the locked version read isn't a dependency's") from None
