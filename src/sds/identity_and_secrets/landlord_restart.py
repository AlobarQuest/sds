"""The landlord's contract for restarting one of the client's apps, stated here once, and its
caller, part of the secret store module's landlord caller (D-130). What every ask shares, the name,
the one refusal, and how an ask is sent (`Asker`), is in `landlord_replies`.

- The ask: one `POST` to `RESTART_PATH` on the landlord's host, with the body
  `{"resource": "<name>", "ask_id": "<ask id>"}` and nothing else. The name is the landlord's for
  one of the client's apps. The ask id names this one restart: a lowercase DNS label, such as a
  uuid, which the caller makes once for each restart it means and sends again each time it asks
  again. An ask id of another shape is the caller's mistake and raises `ValueError` before
  anything is sent.
- `202`: started. Exactly `{"resource", "ask_id"}`, each equal to what was asked. The landlord
  asks the hosting to restart the app at most once for each ask id: asking again with the same
  one answers started again and restarts nothing (rule 21). An ask id the landlord answered
  couldn't check may stay couldn't check, since the hosting may have queued its restart; a caller
  that still means a restart asks with a new ask id.
- `403`: the landlord's one refusal.
- Anything else couldn't check, and the landlord's text never reaches a reason.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import check_rest
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_STATUS,
    RESOURCE,
    Asker,
    Refusal,
    is_a_name,
    is_the_refusal,
)

RESTART_PATH: Final = "/v1/restart"
ASK_ID_KEY: Final = "ask_id"
RESTART_KEYS: Final = frozenset({RESOURCE, ASK_ID_KEY})
RESTARTED_STATUS: Final = 202


class Restart(Enum):
    STARTED = "started"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class RestartAnswer:
    """Started gives the app's name; refused gives the refusal; couldn't check gives a reason.
    Each gives nothing else."""

    answer: Restart
    resource: str | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Restart) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Restart`, and its reason is text")
        started = self.answer is Restart.STARTED
        if is_a_name(self.resource) is not started or (not started and self.resource is not None):
            raise ValueError("started gives the app's name; the others give none")
        check_rest(self.answer is Restart.REFUSED, self.answer is Restart.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def restart_body(resource: str, ask_id: str) -> dict[str, str]:
    """The ask's body, which the start echoes back."""
    return {RESOURCE: resource, ASK_ID_KEY: ask_id}


def restart_answer_from(status: int, body: bytes, resource: str, ask_id: str) -> RestartAnswer:
    """The answer the landlord's reply gives to the ask `ask_id` to restart `resource`."""
    if status == RESTARTED_STATUS:
        if object_from(body) != restart_body(resource, ask_id):
            return couldnt_restart("the landlord's start isn't exactly the name and the ask id")
        return RestartAnswer(Restart.STARTED, resource=resource)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_restart("the landlord's 403 reply isn't the contract's one refusal")
        return RestartAnswer(Restart.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_restart(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_restart(reason: str) -> RestartAnswer:
    return RestartAnswer(Restart.COULDNT_CHECK, reason=reason)


class RestartCaller:
    """Asks the landlord to restart one of the client's apps, through `asker`."""

    def __init__(self, asker: Asker) -> None:
        if not isinstance(asker, Asker):
            raise ValueError("a caller sends through an `Asker`")
        self._asker = asker

    def __repr__(self) -> str:
        return f"RestartCaller({self._asker!r})"

    def restart(self, resource: str, ask_id: str) -> RestartAnswer:
        """Asks the landlord to restart the client's app it names `resource`, once for `ask_id`.
        Asking again with the same ask id is safe and restarts nothing more."""
        if not is_a_name(ask_id):
            raise ValueError("an ask id is a lowercase DNS label, such as a uuid")
        if not is_a_name(resource):
            return RestartAnswer(Restart.REFUSED, refusal=Refusal.NOT_A_NAME)
        reply = self._asker.ask(RESTART_PATH, restart_body(resource, ask_id))
        if isinstance(reply, str):
            return couldnt_restart(reply)
        return restart_answer_from(reply.status, reply.body, resource, ask_id)
