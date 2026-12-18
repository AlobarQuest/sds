"""The landlord's restart as a call: what Release asks the secret store module, and what it replies
(house rule 4; rules 21, 23, 25, 30).

Release asks for one of the member's apps to be restarted in a module call to
`landlord_replies.MODULE`, whose restart caller makes the ask (`landlord_restart`). A call's ask and
a reply's data are text, so each is a JSON object. The ask holds the `resource`, the landlord's name
for the app, and the `ask_id`, and nothing else: the body the landlord's contract sends. The reply
holds the same two, the restart's `answer` by its value, and for refused the refusal's value as
`refused`. The same answer gives the same text.

`ask_id_of` is the one place a work's ask id is made: from the work's name outside the record
(`work_name`) and the count of the Warden's retries, so SDS's own tries hold the same one, and the
landlord restarts the app at most once for them (rule 21). The landlord may keep answering couldn't
check to an ask id it answered couldn't check, so the Warden's retry, a person's decision, asks with
a new one.

A reply never holds a couldn't check's reason, which can come from what the landlord said.
`read_reply` is strict (rule 30) and never raises on the reply: text of any other shape, an unknown
answer or refusal, and a name or ask id other than the ones asked give couldn't check, in fixed
words that never repeat the reply (rule 23). A couldn't check reply gives `COULDNT_RESTART`, so the
caller has one path for every couldn't check.
"""

import hashlib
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
from sds.identity_and_secrets.landlord_restart import (
    ASK_ID_KEY,
    Restart,
    RestartAnswer,
    couldnt_restart,
    restart_body,
)
from sds.identity_and_secrets.named import named
from sds.orchestrator.work_name import WorkName

ASK_KEYS: Final = frozenset({RESOURCE, ASK_ID_KEY})
REPLY_KEYS: Final = ASK_KEYS | {ANSWER}
WITH_REFUSAL: Final = REPLY_KEYS | {REFUSED_KEY}

# An ask id is a lowercase DNS label: this prefix and 32 hex characters of a digest.
ASK_ID_PREFIX: Final = "work-"

COULDNT_RESTART: Final = "the secret store module couldn't check the restart"
NOT_AN_OBJECT: Final = "the restart's reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the restart's reply doesn't hold a restart's answer"
NOT_ITS_KEYS: Final = "the restart's reply's keys aren't the restart's for its answer"
NOT_ASKED: Final = "the restart's reply is about a name or ask id that wasn't asked"
NOT_A_REFUSAL: Final = "the restart's reply's refusal isn't one the landlord gives"
REASONS: Final = frozenset(
    {COULDNT_RESTART, NOT_AN_OBJECT, NOT_AN_ANSWER, NOT_ITS_KEYS, NOT_ASKED, NOT_A_REFUSAL}
)


def ask_id_of(work: WorkName, retries: int) -> str:
    """The ask id of the work's restart after `retries` of the Warden's retries: the same for every
    ask made between them. `work` is the work's name outside, so a recreated work's ask id is never
    the old one's."""
    digest = hashlib.sha256(f"{work}\n{retries}".encode()).hexdigest()
    return ASK_ID_PREFIX + digest[:32]


def ask(resource: str, ask_id: str) -> str:
    """The ask to restart the app the landlord names `resource`, once for `ask_id`. A name or an ask
    id that isn't a landlord name is refused with `ValueError`."""
    return compact_text(_asking(resource, ask_id))


def asked(text: str) -> tuple[str, str]:
    """The name and ask id an ask names, for the module that's asked. Anything but the shape `ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != ASK_KEYS:
        raise ValueError("the ask isn't one JSON object holding a name and an ask id")
    resource, ask_id = body[RESOURCE], body[ASK_ID_KEY]
    if type(resource) is not str or type(ask_id) is not str:
        raise ValueError("the ask's name and ask id aren't text")
    _asking(resource, ask_id)
    return resource, ask_id


def reply(resource: str, ask_id: str, answer: RestartAnswer) -> str:
    """The reply's text for the restart of `resource` for `ask_id`. Anything but a restart's answer,
    or a start for another name, is refused with `ValueError`."""
    if type(answer) is not RestartAnswer:
        raise ValueError("a restart's reply holds a restart's answer")
    written = _asking(resource, ask_id)
    if answer.answer is Restart.STARTED and answer.resource != resource:
        raise ValueError("a start is for the name asked")
    written[ANSWER] = answer.answer.value
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_reply(text: object, resource: str, ask_id: str) -> RestartAnswer:
    """The restart's answer in a reply's text, which is expected to be about `resource` and
    `ask_id`. A name or ask id that isn't one is the caller's mistake, refused with `ValueError`."""
    asking = _asking(resource, ask_id)
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_restart(NOT_AN_OBJECT)
    restart = named(Restart, body.get(ANSWER))
    if restart is None:
        return couldnt_restart(NOT_AN_ANSWER)
    if set(body) != (WITH_REFUSAL if restart is Restart.REFUSED else REPLY_KEYS):
        return couldnt_restart(NOT_ITS_KEYS)
    if {key: body[key] for key in asking} != asking:
        return couldnt_restart(NOT_ASKED)
    if restart is Restart.STARTED:
        return RestartAnswer(Restart.STARTED, resource=resource)
    if restart is Restart.REFUSED:
        refusal = refusal_named(body[REFUSED_KEY])
        if refusal is None:
            return couldnt_restart(NOT_A_REFUSAL)
        return RestartAnswer(Restart.REFUSED, refusal=refusal)
    return couldnt_restart(COULDNT_RESTART)


def _asking(resource: str, ask_id: str) -> dict[str, str]:
    if not is_a_name(resource):
        raise ValueError("a restart names the landlord's name for one of the client's apps")
    if not is_a_name(ask_id):
        raise ValueError("an ask id is a lowercase DNS label")
    return restart_body(resource, ask_id)
