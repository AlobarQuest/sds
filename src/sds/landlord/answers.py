"""An ask's answer, as the server sends it and logs it, and the answers every ask shares."""

from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS, Refusal

MALFORMED: Final = 400
COULDNT_CHECK: Final = 503


@dataclass(frozen=True)
class Answer:
    """An ask's status and JSON body, if any, and what its log line says: the resource asked for,
    and the reason for a 503, or for a refusal that has one. Only a body can hold a secret, a
    token's, and a body isn't logged."""

    status: int
    body: dict[str, object] | None = None
    resource: str | None = None
    reason: str = ""


def refused(resource: str) -> Answer:
    """The landlord's one refusal (rule 18)."""
    return Answer(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}, resource)


def off_branch(resource: str) -> Answer:
    """The refusal of a commit not on the branch the hosting deploys the app from."""
    return Answer(REFUSED_STATUS, {REFUSED_KEY: Refusal.COMMIT_NOT_ON_BRANCH.value}, resource)


def couldnt_check(resource: str | None, reason: str) -> Answer:
    return Answer(COULDNT_CHECK, resource=resource, reason=reason)
