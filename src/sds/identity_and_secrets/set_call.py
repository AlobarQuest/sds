"""The landlord's set as a call: what Release asks the secret store module, and what it replies.

Release asks for one named variable of the member's app to be set in a module call to
`landlord_replies.MODULE`, whose landlord caller makes the ask. A call's ask and a reply's data are
text, so each is a JSON object. The ask holds the `resource`, the landlord's name for the app, the
variable's `name`, and its `value`, and nothing else: the body the landlord's contract sends
(`landlord_set`). The module needs the value, so the ask holds it; a reply never does. The reply
holds the name and the variable's name, the set's `answer` by its value, and for refused the
refusal's value as `refused`. The same answer gives the same text.

A reply never holds a couldn't check's reason, which can come from what the landlord said.
`read_reply` is strict (rule 30) and never raises on the reply: text of any other shape, an
unknown answer or refusal, and a name or variable other than the ones asked give couldn't check, in
fixed words that never repeat the reply (rule 23). A couldn't check reply gives `COULDNT_SET`, so
the caller has one path for every couldn't check.
"""

from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.landlord_replies import (
    ANSWER,
    REFUSED_KEY,
    RESOURCE,
    is_a_name,
    refusal_named,
)
from sds.identity_and_secrets.landlord_set import (
    NAME_KEY,
    VALUE_KEY,
    SetAnswer,
    SetVariable,
    check_variable,
    couldnt_set,
    is_a_variable_name,
    set_body,
    set_echo,
)
from sds.identity_and_secrets.named import named

ASK_KEYS: Final = frozenset({RESOURCE, NAME_KEY, VALUE_KEY})
REPLY_KEYS: Final = frozenset({RESOURCE, NAME_KEY, ANSWER})
WITH_REFUSAL: Final = REPLY_KEYS | {REFUSED_KEY}

COULDNT_SET: Final = "the secret store module couldn't check the set"
NOT_AN_OBJECT: Final = "the set's reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the set's reply doesn't hold a set's answer"
NOT_ITS_KEYS: Final = "the set's reply's keys aren't the set's for its answer"
NOT_ASKED: Final = "the set's reply is about a name or variable that wasn't asked"
NOT_A_REFUSAL: Final = "the set's reply's refusal isn't one the landlord gives"
REASONS: Final = frozenset(
    {COULDNT_SET, NOT_AN_OBJECT, NOT_AN_ANSWER, NOT_ITS_KEYS, NOT_ASKED, NOT_A_REFUSAL}
)


def ask(resource: str, name: str, value: str) -> str:
    """The ask to set the variable `name` to `value` on the app the landlord names `resource`. A
    name, variable, or value of another shape is refused with `ValueError`, which repeats none."""
    check_variable(name, value)
    _asking(resource, name)
    return compact_text(set_body(resource, name, value))


def asked(text: str) -> tuple[str, str, str]:
    """The name, variable, and value an ask names, for the module that's asked. Anything but the
    shape `ask` writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != ASK_KEYS:
        raise ValueError("the ask isn't one JSON object holding a name, a variable, and a value")
    resource, name, value = body[RESOURCE], body[NAME_KEY], body[VALUE_KEY]
    if type(resource) is not str or type(name) is not str or type(value) is not str:
        raise ValueError("the ask's name, variable, and value aren't text")
    check_variable(name, value)
    _asking(resource, name)
    return resource, name, value


def reply(resource: str, name: str, answer: SetAnswer) -> str:
    """The reply's text for the set of `name` on `resource`. Anything but a set's answer, or a set
    of another name or variable, is refused with `ValueError`."""
    if type(answer) is not SetAnswer:
        raise ValueError("a set's reply holds a set's answer")
    written: dict[str, str] = _asking(resource, name)
    if answer.answer is SetVariable.SET and (answer.resource, answer.name) != (resource, name):
        raise ValueError("a set is of the name and variable asked")
    written[ANSWER] = answer.answer.value
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_reply(text: object, resource: str, name: str) -> SetAnswer:
    """The set's answer in a reply's text, which is expected to be about `resource` and `name`. A
    name or variable that isn't one is the caller's mistake, refused with `ValueError`."""
    asking = _asking(resource, name)
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_set(NOT_AN_OBJECT)
    answer = named(SetVariable, body.get(ANSWER))
    if answer is None:
        return couldnt_set(NOT_AN_ANSWER)
    if set(body) != (WITH_REFUSAL if answer is SetVariable.REFUSED else REPLY_KEYS):
        return couldnt_set(NOT_ITS_KEYS)
    if {key: body[key] for key in asking} != asking:
        return couldnt_set(NOT_ASKED)
    if answer is SetVariable.SET:
        return SetAnswer(SetVariable.SET, resource=resource, name=name)
    if answer is SetVariable.REFUSED:
        refusal = refusal_named(body[REFUSED_KEY])
        if refusal is None:
            return couldnt_set(NOT_A_REFUSAL)
        return SetAnswer(SetVariable.REFUSED, refusal=refusal)
    return couldnt_set(COULDNT_SET)


def _asking(resource: str, name: str) -> dict[str, str]:
    if not is_a_name(resource):
        raise ValueError("a set names the landlord's name for one of the client's apps")
    if not is_a_variable_name(name):
        raise ValueError("a set names a variable's name of the contract's shape")
    return set_echo(resource, name)
