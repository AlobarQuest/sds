"""The steps a call takes on every path Change Manager's credential opens, before the path's own:
the client's paths (`sds.instance.web.client_paths`) and the Warden's act
(`sds.instance.web.wardens_paths`) (HQ decisions D-105, D-128, D-129, and D-131).

Each call is checked in this order (rule 30):

1. **Change Manager's credential,** in the `X-Change-Manager-Credential` header. One header that
   opens the paths goes on. Anything else is a 403 in the error shape, with a log line that says why
   (missing, more than one, blank, or wrong) and never the value. The body isn't read, so a caller
   the credential doesn't prove can't make the instance read a body of any size or shape.
2. **The login token,** in one `Authorization: Bearer <token>` header (the scheme in any case). A
   missing or other one is refused as the login's, and the body isn't read. The path checks the
   token itself, before it reads a field; nothing here checks it.
3. **The body,** read whole and given to the path as it arrived. A body that isn't one JSON object,
   or repeats a name, arrives with no fields, and so does one that holds a field the path doesn't
   take, once the path asks for `only` its own; the path refuses it after its token check.

`opened` builds the first two steps as one dependency, and `arrived` builds all three. Each answer
has its own status: stored 200, refused 400, and couldn't check 503 (build quality 2). `reply` says
only which, and for a refusal the `Refusal` member's name: never the reason, the token, or what
arrived (rule 23).

A step that logs takes its event's prefix from the path that calls it, so each path's lines keep
their own name; no line names a value that arrived.
"""

import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Annotated, Any, Final

import structlog
from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from sds.identity_and_secrets.change_manager_credential import ChangeManagerCredential
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import IntakeAnswer, Refusal, Taken, couldnt_check, refused
from sds.intake.keeping import has_a_zone

CREDENTIAL_HEADER: Final = "X-Change-Manager-Credential"
BEARER: Final = "bearer"
STATUSES: Final = MappingProxyType(
    {Taken.STORED: 200, Taken.REFUSED: 400, Taken.COULDNT_CHECK: 503}
)
NO_FIELDS: Final[Mapping[str, Any]] = MappingProxyType({})
NO_TOKEN: Final = refused(Refusal.LOGIN_REFUSED, "no one bearer token in Authorization")
NO_TIME: Final = couldnt_check("the instance's clock didn't give a time with a zone")

LOG = structlog.get_logger(__name__)


@dataclass(frozen=True)
class OpenedCall:
    """A call the credential opened: its token, or None when it has no one bearer token, and its
    body's fields as JSON gave them, or none."""

    token: SecretValue | None
    fields: Mapping[str, Any]


class _RepeatedNameError(ValueError):
    """A JSON object names a field twice."""


def opened(
    credential: ChangeManagerCredential, prefix: str
) -> Callable[[Request], SecretValue | None]:
    """The dependency that takes the first two steps, logging a refused credential as `prefix`'s."""

    def token_of(request: Request) -> SecretValue | None:
        return _opened(credential, request, prefix)

    return token_of


def arrived(
    credential: ChangeManagerCredential, prefix: str
) -> Callable[..., Awaitable[OpenedCall]]:
    """The dependency that takes all three steps, reading the body only of a call with a token."""

    async def call_of(
        request: Request, token: Annotated[SecretValue | None, Depends(opened(credential, prefix))]
    ) -> OpenedCall:
        if token is None:
            return OpenedCall(None, NO_FIELDS)
        return OpenedCall(token, _fields_of(await request.body()))

    return call_of


def only(fields: Mapping[str, Any], taken: frozenset[str]) -> Mapping[str, Any]:
    """The fields, when the path takes each; otherwise none, which the path refuses."""
    return fields if fields.keys() <= taken else NO_FIELDS


def given(fields: Mapping[str, Any], name: str) -> Any:
    """A field as JSON gave it, of any type, or None when it didn't arrive. The path checks it."""
    return fields.get(name)


def ready(
    call: OpenedCall, clock: Callable[[], datetime]
) -> tuple[SecretValue, datetime] | IntakeAnswer:
    """The token and the clock's time, or the answer that comes first: no token, or a clock that
    gives no time with a zone, which is the instance's fault, never the caller's refusal."""
    if call.token is None:
        return NO_TOKEN
    at = clock()
    if type(at) is datetime and has_a_zone(at):
        return call.token, at
    return NO_TIME


def reply(prefix: str, path: str, answer: IntakeAnswer) -> JSONResponse:
    """The answer's status and what the caller may know of it, logged as `prefix`'s."""
    said = {"taken": answer.taken.value}
    refusal = answer.refusal.name if answer.refusal is not None else None
    if refusal is not None:
        said["refusal"] = refusal
    log = LOG.info if answer.taken is Taken.STORED else LOG.warning
    log(f"{prefix} answered", path=path, taken=answer.taken.value, refusal=refusal)
    return JSONResponse(said, status_code=STATUSES[answer.taken])


def _opened(
    credential: ChangeManagerCredential, request: Request, prefix: str
) -> SecretValue | None:
    """The token of a call the credential opens, or None when it has no one bearer token. A
    credential that doesn't open the paths is a 403, and nothing else is looked at."""
    why = _credential_refusal(credential, request.headers.getlist(CREDENTIAL_HEADER))
    if why:
        LOG.warning(f"{prefix} credential refused", path=request.url.path, why=why)
        raise HTTPException(403)
    return _bearer(request.headers.getlist("Authorization"))


def _credential_refusal(credential: ChangeManagerCredential, given: list[str]) -> str:
    """Why the headers given don't open the paths, or empty when they do."""
    if not given:
        return "missing"
    if len(given) > 1:
        return "more than one"
    try:
        presented = SecretValue(given[0])
    except ValueError:
        # Not swallowed: a blank credential, or one with space around it, opens nothing.
        return "blank"
    return "" if credential.opens(presented) else "wrong"


def _bearer(given: list[str]) -> SecretValue | None:
    """The token of the one `Authorization: Bearer` header, or None."""
    if len(given) != 1:
        return None
    scheme, _, value = given[0].partition(" ")
    if scheme.lower() != BEARER:
        return None
    try:
        return SecretValue(value)
    except ValueError:
        # Not swallowed: a blank token, or one with space around it, is no token.
        return None


def _fields_of(body: bytes) -> Mapping[str, Any]:
    """The fields of a body that's one JSON object naming each field once; otherwise none."""
    try:
        fields = json.loads(body, object_pairs_hook=_once_each)
    except (ValueError, RecursionError):
        # Not swallowed: a body that isn't JSON has no fields, and the path refuses it by name.
        return NO_FIELDS
    return fields if isinstance(fields, dict) else NO_FIELDS


def _once_each(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise _RepeatedNameError("a JSON object names a field twice")
    return fields
