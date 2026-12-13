"""The spec form read as a call: what Make asks the toolchain module, and what it replies.

Make asks for the form of one dependency's spec in npm's manifest at the round's base commit, in a
module call to `MODULE`; `spec_form_read` answers it. A call's ask and a reply's data are text, so
each is a JSON object. The ask holds the dependency's `name` and the `commit`, and nothing else.

The reply holds the ask's two, the read's `answer` by its value, and only what that answer gives:
the form by `SpecForm`'s value as `form`, or the refusal by `Refusal`'s value as `refusal`. A reply
never holds the manifest's text, a version spec, or a reason's words. The same answer gives the
same text.

`read_reply` is strict (rule 30): text of any other shape, a missing or extra key, a name or commit
other than the ask's, and a value outside its set raise `CouldntCheck`, with a reason in fixed words
that never repeats the reply.
"""

from enum import Enum
from typing import Final

from sds.checks.json_text import compact_text
from sds.modules.github._call_json import commit_in, json_object
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.reader import a_dependency_name
from sds.modules.github.repository import a_commit
from sds.modules.toolchain.npm import Refusal, SpecForm
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead

MODULE: Final = "toolchain"
WHAT: Final = "the spec form read"

ASK_KEYS: Final = frozenset({"name", "commit"})
REPLY_KEYS: Final = ASK_KEYS | {"answer"}
WITH_FORM: Final = REPLY_KEYS | {"form"}
WITH_REFUSAL: Final = REPLY_KEYS | {"refusal"}
_KEYS: Final = {
    SpecFormRead.FORM: WITH_FORM,
    SpecFormRead.REFUSED: WITH_REFUSAL,
    SpecFormRead.NO_MANIFEST: REPLY_KEYS,
    SpecFormRead.COULDNT_CHECK: REPLY_KEYS,
}


def ask(name: str, commit: str) -> str:
    """The ask for the form of `name`'s spec at `commit`. Anything but a dependency's name in npm's
    form and a commit is refused with `ValueError`."""
    return compact_text(_asking(name, commit))


def asked(text: str) -> tuple[str, str]:
    """The name and commit an ask names, for the module that's asked. Anything but the shape `ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    try:
        return _named(json_object(text, WHAT), ASK_KEYS)
    except CouldntCheck as refused:
        raise ValueError(str(refused)) from None


def reply(name: str, commit: str, answer: SpecFormAnswer) -> str:
    """The reply's text for `answer`, the read of `name`'s spec form at `commit`."""
    if type(answer) is not SpecFormAnswer:
        raise ValueError("a spec form read's reply is for a SpecFormAnswer")
    body = _asking(name, commit) | {"answer": answer.answer.value}
    if answer.form is not None:
        body["form"] = answer.form.value
    if answer.refusal is not None:
        body["refusal"] = answer.refusal.value
    return compact_text(body)


def read_reply(text: object, ask_text: str) -> SpecFormAnswer:
    """The answer in a reply's text, which is expected to be for the ask `ask_text`. An ask that
    isn't the shape `ask` writes is the caller's mistake: `ValueError`, as from `asked`."""
    expected = asked(ask_text)
    body = json_object(text, WHAT)
    answer = _case(body.get("answer"), SpecFormRead, "answer")
    if _named(body, _KEYS[answer]) != expected:
        raise CouldntCheck("the reply is for a dependency or commit not asked for")
    if answer is SpecFormRead.FORM:
        return SpecFormAnswer(answer, form=_case(body["form"], SpecForm, "form"))
    if answer is SpecFormRead.REFUSED:
        return SpecFormAnswer(answer, refusal=_case(body["refusal"], Refusal, "refusal"))
    return SpecFormAnswer(answer)


def _asking(name: str, commit: str) -> dict[str, object]:
    return {"name": a_dependency_name(name), "commit": a_commit(commit)}


def _named(body: dict[str, object], keys: frozenset[str]) -> tuple[str, str]:
    """The name and commit in `body`, whose keys have to be `keys`."""
    if set(body) != keys:
        raise CouldntCheck("the keys aren't the spec form read's")
    try:
        name = a_dependency_name(body["name"])
    except ValueError:
        # Not swallowed: a name that isn't npm's form is couldn't check, with this fixed reason.
        raise CouldntCheck("the name in the spec form read isn't a dependency's") from None
    return name, commit_in(body, "commit", WHAT)


def _case[E: Enum](said: object, cases: type[E], key: str) -> E:
    """The case of `cases` whose value `said` is."""
    case = next((each for each in cases if each.value == said), None)
    if type(said) is not str or case is None:
        raise CouldntCheck(f"the reply's {key} isn't one the spec form read gives")
    return case
