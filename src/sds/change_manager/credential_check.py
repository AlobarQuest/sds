"""Change Manager's credential check path: `GET` `CREDENTIAL_CHECK_PATH` (rule 16, for a rotation).

Each ask makes the caller's one check (`Caller.check_credential`): a read of the instance's record
with Change Manager's credential as it's placed at that moment and no login. The reply is 200 with
one field, `answer`, holding passed, failed, or couldn't check as `Answer` spells them, and no cache
may keep it. No secret goes in or out (rule 23): it takes nothing from the request, and gives
no credential, token, or fingerprint. It needs no sign-in, and opens nothing else; the instance asks
it after a rotation places a new value, and judges its reply itself.
"""

from typing import Final, Protocol

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH
from sds.checks.result import Answer

ANSWER_FIELD: Final = "answer"


class ChecksTheCredential(Protocol):
    def check_credential(self) -> Answer: ...


def credential_check_route(caller: ChecksTheCredential) -> APIRouter:
    """The path, answering with `caller`'s check."""
    routes = APIRouter()

    @routes.get(CREDENTIAL_CHECK_PATH)
    def credential_check() -> JSONResponse:
        answer = caller.check_credential()
        return JSONResponse({ANSWER_FIELD: answer.value}, headers={"Cache-Control": "no-store"})

    return routes
