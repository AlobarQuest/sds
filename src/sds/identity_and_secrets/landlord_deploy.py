"""The landlord's contract for deploying one of the client's apps at a commit, stated here once.
What every ask shares, the name and the one refusal, is in `landlord_replies`.

- The ask: one `POST` to `DEPLOY_PATH` on the landlord's host, with the body
  `{"resource": "<name>", "commit": "<commit>"}` and nothing else. The name is the landlord's for
  one of the client's apps; the commit is 40 lowercase hex characters (`COMMIT`). A commit of
  another shape is the caller's mistake and raises `ValueError` before anything is sent.
- `202`: started. Exactly `{"resource", "commit"}`, each equal to what was asked: a start for
  another app or another commit isn't the start asked for.
- `403`: exactly one of `DEPLOY_REFUSALS`: the landlord's one refusal, `not_on_the_list`, as for
  every ask, or `commit_not_on_branch`: the commit isn't on the branch the hosting deploys the app
  from, by GitHub's compare. Either way nothing was deployed.
- Anything else couldn't check, and the landlord's text never reaches a reason. Asking again for
  the same name and commit is safe and answers started again, since it deploys the same commit
  (rule 21); there's no "already running" answer.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.checks.word_list import COMMIT
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
    is_a_name,
    refusal_among,
)
from sds.identity_and_secrets.outbound import Permit

DEPLOY_PATH: Final = "/v1/deploy"
COMMIT_KEY: Final = "commit"
STARTED_STATUS: Final = 202
DEPLOY_REFUSALS: Final = frozenset({Refusal.NOT_ON_THE_LIST, Refusal.COMMIT_NOT_ON_BRANCH})


class Deploy(Enum):
    STARTED = "started"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class DeployAnswer:
    """Started gives the name and the commit; refused gives the refusal; couldn't check gives a
    reason. Each gives nothing else."""

    answer: Deploy
    resource: str | None = None
    commit: str | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Deploy) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Deploy`, and its reason is text")
        started = self.answer is Deploy.STARTED
        if started and not (is_a_name(self.resource) and is_a_commit(self.commit)):
            raise ValueError("started gives a name and a commit of the contract's shapes")
        if not started and (self.resource, self.commit) != (None, None):
            raise ValueError("only started gives a name and a commit")
        if (self.answer is Deploy.REFUSED) is not isinstance(self.refusal, Refusal):
            raise ValueError("refused gives a refusal; the other answers give none")
        if (self.answer is Deploy.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def is_a_commit(commit: object) -> bool:
    return isinstance(commit, str) and COMMIT.fullmatch(commit) is not None


def deploy_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == DEPLOY_PATH

    return permit


def deploy_body(resource: str, commit: str) -> dict[str, str]:
    """The ask's body, which the start echoes back."""
    return {RESOURCE: resource, COMMIT_KEY: commit}


def deploy_answer_from(status: int, body: bytes, resource: str, commit: str) -> DeployAnswer:
    """The answer the landlord's reply gives to the ask for `resource` at `commit`."""
    if status == STARTED_STATUS:
        if object_from(body) != deploy_body(resource, commit):
            return couldnt_deploy(
                "the landlord's start isn't exactly the name and the commit asked for"
            )
        return DeployAnswer(Deploy.STARTED, resource=resource, commit=commit)
    if status == REFUSED_STATUS:
        refusal = refusal_among(body, DEPLOY_REFUSALS)
        if refusal is None:
            return couldnt_deploy("the landlord's 403 reply isn't one of the deploy's refusals")
        return DeployAnswer(Deploy.REFUSED, refusal=refusal)
    return couldnt_deploy(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_deploy(reason: str) -> DeployAnswer:
    return DeployAnswer(Deploy.COULDNT_CHECK, reason=reason)
