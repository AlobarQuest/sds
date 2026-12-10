"""The landlord's deploy as a call: what Release asks the secret store module, and what it replies.

Release asks for the member's app to be deployed at the merged commit in a module call to
`landlord_replies.MODULE`, whose landlord caller makes the ask. A call's ask and a reply's data are
text, so each is a JSON object. The ask holds the `resource`, the landlord's name for the app, and
the `commit`, and nothing else: the body the landlord's contract sends (`landlord_deploy`). The
reply holds the same two, the deploy's `answer` by its value, and for refused the refusal's value
as `refused`. The same answer gives the same text.

A reply never holds a couldn't check's reason, which can come from what the landlord said.
`read_reply` is strict (rule 30) and never raises on the reply: text of any other shape, an
unknown answer or refusal, and a name or commit other than the ones asked give couldn't check, in
fixed words that never repeat the reply (rule 23). A couldn't check reply gives `COULDNT_DEPLOY`,
so the caller has one path for every couldn't check.
"""

from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.landlord_deploy import (
    COMMIT_KEY,
    Deploy,
    DeployAnswer,
    couldnt_deploy,
    deploy_body,
    is_a_commit,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, RESOURCE, Refusal, is_a_name

ANSWER: Final = "answer"
ASK_KEYS: Final = frozenset({RESOURCE, COMMIT_KEY})
REPLY_KEYS: Final = ASK_KEYS | {ANSWER}
WITH_REFUSAL: Final = REPLY_KEYS | {REFUSED_KEY}

COULDNT_DEPLOY: Final = "the secret store module couldn't check the deploy"
NOT_AN_OBJECT: Final = "the deploy's reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the deploy's reply doesn't hold a deploy's answer"
NOT_ITS_KEYS: Final = "the deploy's reply's keys aren't the deploy's for its answer"
NOT_ASKED: Final = "the deploy's reply is about a name or commit that wasn't asked"
NOT_A_REFUSAL: Final = "the deploy's reply's refusal isn't one the landlord gives"
REASONS: Final = frozenset(
    {COULDNT_DEPLOY, NOT_AN_OBJECT, NOT_AN_ANSWER, NOT_ITS_KEYS, NOT_ASKED, NOT_A_REFUSAL}
)


def ask(resource: str, commit: str) -> str:
    """The ask to deploy the app the landlord names `resource` at `commit`. A name that isn't a
    landlord name, or a commit that isn't one, is refused with `ValueError`."""
    return compact_text(_asking(resource, commit))


def asked(text: str) -> tuple[str, str]:
    """The name and commit an ask names, for the module that's asked. Anything but the shape `ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != ASK_KEYS:
        raise ValueError("the ask isn't one JSON object holding a name and a commit")
    resource, commit = body[RESOURCE], body[COMMIT_KEY]
    if type(resource) is not str or type(commit) is not str:
        raise ValueError("the ask's name and commit aren't text")
    _asking(resource, commit)
    return resource, commit


def reply(resource: str, commit: str, answer: DeployAnswer) -> str:
    """The reply's text for the deploy of `resource` at `commit`. Anything but a deploy's answer,
    or a start for another name or commit, is refused with `ValueError`."""
    if type(answer) is not DeployAnswer:
        raise ValueError("a deploy's reply holds a deploy's answer")
    written = _asking(resource, commit)
    if answer.answer is Deploy.STARTED and (answer.resource, answer.commit) != (resource, commit):
        raise ValueError("a start is for the name and commit asked")
    written[ANSWER] = answer.answer.value
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_reply(text: object, resource: str, commit: str) -> DeployAnswer:
    """The deploy's answer in a reply's text, which is expected to be about `resource` and
    `commit`. A name or commit that isn't one is the caller's mistake, refused with `ValueError`."""
    asking = _asking(resource, commit)
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_deploy(NOT_AN_OBJECT)
    deploy = next((each for each in Deploy if each.value == body.get(ANSWER)), None)
    if deploy is None:
        return couldnt_deploy(NOT_AN_ANSWER)
    if set(body) != (WITH_REFUSAL if deploy is Deploy.REFUSED else REPLY_KEYS):
        return couldnt_deploy(NOT_ITS_KEYS)
    if {key: body[key] for key in asking} != asking:
        return couldnt_deploy(NOT_ASKED)
    if deploy is Deploy.STARTED:
        return DeployAnswer(Deploy.STARTED, resource=resource, commit=commit)
    if deploy is Deploy.REFUSED:
        refusal = next((each for each in Refusal if each.value == body[REFUSED_KEY]), None)
        if refusal is None:
            return couldnt_deploy(NOT_A_REFUSAL)
        return DeployAnswer(Deploy.REFUSED, refusal=refusal)
    return couldnt_deploy(COULDNT_DEPLOY)


def _asking(resource: str, commit: str) -> dict[str, str]:
    if not is_a_name(resource):
        raise ValueError("a deploy names the landlord's name for one of the client's apps")
    if not is_a_commit(commit):
        raise ValueError("a commit is 40 lowercase hex characters")
    return deploy_body(resource, commit)
