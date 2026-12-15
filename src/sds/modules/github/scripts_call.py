"""The scripts read as a call: whether the `scripts` in npm's manifest at the repository's root
differ between a candidate's base and its commit, what Verify asks the GitHub module, and what the
module replies (rule 34).

`read` reads the manifest at each commit through the reader's `manifest_text`, and compares the two
`scripts` objects as JSON values. A manifest that's not there, or has no `scripts`, has none, so two
with none are the same. A manifest that isn't one JSON object, `scripts` that isn't an object, and
either read that isn't the answer are couldn't check. Never not there.

A call's ask and a reply's data are text, so each is a JSON object. The ask holds `scripts_from`,
the base, and `scripts_at`, the commit. The reply holds both, the read's `answer` by its value, and,
only when that answer is the answer, `differ`, true or false; never a script. `read_reply` is
strict: text of any other shape, an answer of not there, and a reply about another base or commit
are couldn't check, with a reason in fixed words that never repeats the reply (rules 23 and 30).
"""

from typing import Final

from sds.checks.json_text import compact_text
from sds.modules.github._call_json import commit_in, json_object
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.reader import GitHubReader
from sds.modules.github.repository import a_commit

WHAT: Final = "the scripts read"
ASKED: Final = "whether the scripts in npm's manifest differ from the candidate's base"
COULDNT_READ: Final = "the GitHub module couldn't check the scripts read"
NOT_READ: Final = "npm's manifest couldn't be read at the base or the commit"
MANIFEST_READ: Final = "npm's manifest"
SCRIPTS: Final = "scripts"

ASK_KEYS: Final = frozenset({"scripts_from", "scripts_at"})
REPLY_KEYS: Final = ASK_KEYS | {"answer"}
WITH_DIFFER: Final = REPLY_KEYS | {"differ"}


def read(reader: GitHubReader, base: str, commit: str) -> GitHubAnswer[bool]:
    """Whether the scripts at `commit` differ from those at `base`, read through `reader`."""
    a_commit(base)
    a_commit(commit)
    try:
        differ = _scripts(reader, base) != _scripts(reader, commit)
    except CouldntCheck as refused:
        # Not swallowed: a manifest that can't be read is couldn't check, with this fixed reason.
        return GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=str(refused))
    return GitHubAnswer(ASKED, Read.THE_ANSWER, differ)


def ask(base: str, commit: str) -> str:
    """The ask for whether the scripts differ between `base` and `commit`. Anything but two commits
    is refused with `ValueError`."""
    return compact_text({"scripts_from": a_commit(base), "scripts_at": a_commit(commit)})


def asked(text: str) -> tuple[str, str]:
    """The base and commit an ask names, for the module that's asked. Anything but the shape `ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        body = json_object(text, WHAT)
        if set(body) != ASK_KEYS:
            raise CouldntCheck("the ask's keys aren't the scripts read's")
        return commit_in(body, "scripts_from", WHAT), commit_in(body, "scripts_at", WHAT)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(base: str, commit: str, differ: GitHubAnswer[bool]) -> str:
    """The reply's text for the scripts read of `base` and `commit`. An answer of not there, which
    the scripts read never gives, is refused with `ValueError`."""
    body: dict[str, object] = {
        "scripts_from": a_commit(base),
        "scripts_at": a_commit(commit),
        "answer": differ.answer.value,
    }
    if differ.answer is Read.NOT_THERE:
        raise ValueError("the scripts read never gives not there")
    if differ.answer is Read.COULDNT_CHECK:
        return compact_text(body)
    if type(differ.value) is not bool:
        raise ValueError("the scripts read's answer is true or false")
    return compact_text(body | {"differ": differ.value})


def read_reply(text: object, base: str, commit: str) -> GitHubAnswer[bool]:
    """The scripts read in a reply's text, which is expected to compare `base` and `commit`."""
    a_commit(base)
    a_commit(commit)
    try:
        return GitHubAnswer(ASKED, Read.THE_ANSWER, _differ_in(text, base, commit))
    except CouldntCheck as refused:
        # Not swallowed: a reply that can't be read is couldn't check, with this fixed reason.
        return GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason=str(refused))


def _scripts(reader: GitHubReader, commit: str) -> object:
    """The `scripts` in npm's manifest at `commit`, or None when it has none."""
    manifest = reader.manifest_text(commit)
    if manifest.answer is Read.NOT_THERE:
        return None
    if manifest.answer is not Read.THE_ANSWER:
        raise CouldntCheck(NOT_READ)
    scripts = json_object(manifest.value, MANIFEST_READ).get(SCRIPTS)
    if scripts is not None and type(scripts) is not dict:
        raise CouldntCheck("the scripts in npm's manifest aren't an object")
    return scripts


def _differ_in(text: object, base: str, commit: str) -> bool:
    body = json_object(text, WHAT)
    said = body.get("answer")
    read = next((each for each in Read if each.value == said), None)
    if type(said) is not str or read is None:
        raise CouldntCheck("the reply's answer isn't a read's answer")
    if set(body) != (WITH_DIFFER if read is Read.THE_ANSWER else REPLY_KEYS):
        raise CouldntCheck("the reply's keys aren't the scripts read's for its answer")
    compared = (commit_in(body, "scripts_from", WHAT), commit_in(body, "scripts_at", WHAT))
    if compared != (base, commit):
        raise CouldntCheck("the reply compares a base or commit that isn't the candidate's")
    if read is Read.NOT_THERE:
        raise CouldntCheck("the reply says not there, which the scripts read never gives")
    if read is Read.COULDNT_CHECK:
        raise CouldntCheck(COULDNT_READ)
    differ = body["differ"]
    if type(differ) is not bool:
        raise CouldntCheck("the reply's differ isn't true or false")
    return differ
