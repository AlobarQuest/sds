"""The Warden's read: `GET /warden/record`, the instance's fifth path, beside the client's three and
the Warden's act (HQ decisions D-128, D-129, and D-131).

It gives every work of this instance's client, in the form the client's read gives it, to the
Warden, for Change Manager's Warden's view. Change Manager's credential opens it, as it opens every
path, and it takes only the Warden's login on a token made for the Warden's system-wide view: the
Warden's login checker checks the token, and the client's never sees this path. The client's read
refuses the Warden's token in the same way.

It's checked as `sds.instance.web.arriving` states (rule 30): the credential, then the bearer
token, and no body is read. Then it's `sds.instance.web.record_read`'s read, expecting the Warden.
A read isn't an act: it adds nothing to the record, and names no one in it (rule 11).
"""

from collections.abc import Callable
from typing import Annotated, Final

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web.arriving import opened
from sds.instance.web.record_read import read_for
from sds.instance.web.wire import WARDENS_RECORD
from sds.intake.keeping import ChecksALogin
from sds.orchestrator.actors import ActorKind
from sds.record.onboardings import Onboardings
from sds.record.work_list import WorkList

PREFIX: Final = "Warden's path"


def wardens_read(
    checker: ChecksALogin,
    credential: ChangeManagerCredential,
    record: WorkList,
    members: Callable[[], object],
    onboardings: Onboardings,
) -> APIRouter:
    """`checker` checks the Warden's login token; `members` gives the client's members, a
    `Portfolio` or `Unread`; `onboardings` is the client's member record, read only."""
    if type(credential) is not ChangeManagerCredential:
        raise ValueError("the Warden's read is opened only by Change Manager's credential check")
    routes = APIRouter()
    token_of = opened(credential, PREFIX)

    @routes.get(WARDENS_RECORD)
    def read(token: Annotated[SecretValue | None, Depends(token_of)]) -> JSONResponse:
        expects = ActorKind.WARDEN
        return read_for(
            PREFIX, WARDENS_RECORD, checker, expects, record, members, onboardings, token
        )

    return routes
