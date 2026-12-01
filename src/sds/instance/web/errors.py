"""The one JSON error body, and the handlers that give it for a refused request.

Every error the application gives is `{"error": {"code", "message", "request_id"}}`. The message is
generic: what went wrong in detail goes to the log, never to the caller. A refused request's own
detail and input aren't repeated, because a later route's detail, or the caller's input, can hold
a secret.
"""

from collections.abc import Mapping
from http import HTTPStatus
from typing import Final

from asgi_correlation_id import correlation_id
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

INTERNAL_ERROR: Final = "internal_error"
INTERNAL_MESSAGE: Final = (
    "the server couldn't complete this request; quote the request id when you report it"
)
INVALID_REQUEST: Final = "invalid_request"
INVALID_MESSAGE: Final = "the request isn't one this route takes"
# The codes of the refusals the router gives. A code is fixed here, never taken from Python's
# phrase for the status, which changes between Python versions (422's, for one, in 3.13). Any
# other status is coded by its number.
CODES: Final = {404: "not_found", 405: "method_not_allowed"}


def error_body(code: str, message: str) -> dict[str, dict[str, str | None]]:
    """The error body, with this request's id."""
    return {"error": {"code": code, "message": message, "request_id": correlation_id.get()}}


def refused(status: int, headers: Mapping[str, str] | None = None) -> JSONResponse:
    """A refused request's answer, coded and worded from its status alone."""
    try:
        phrase = HTTPStatus(status).phrase
    except ValueError:
        # A status HTTP doesn't name: the answer still has the error shape.
        phrase = "Error"
    code = CODES.get(status, f"http_{status}")
    return JSONResponse(error_body(code, phrase), status_code=status, headers=headers)


async def answer_http_error(_request: Request, error: Exception) -> JSONResponse:
    """A route's refusal, or no route for the path or the method. The headers stay, because a
    405's `Allow` header is part of the answer."""
    if not isinstance(error, HTTPException):
        raise TypeError("this handler answers HTTPException")
    return refused(error.status_code, error.headers)


async def answer_invalid_request(_request: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, RequestValidationError):
        raise TypeError("this handler answers RequestValidationError")
    return JSONResponse(error_body(INVALID_REQUEST, INVALID_MESSAGE), status_code=422)
