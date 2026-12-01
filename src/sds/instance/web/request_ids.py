"""A fresh request id for every request, in a response header and in every log line for it.

asgi-correlation-id makes the id and returns it in the `X-Request-ID` header. By default it keeps an
id the caller sends; here every caller's id is refused, so each request gets one this application
made (rule 30: what arrives from outside isn't used as our own fact). The library then logs that it
made a new id, naming only the new one.

`BindRequestId` binds the id into structlog's context variables, so each line logged for the
request holds it.
"""

from typing import Final

import structlog
from asgi_correlation_id import correlation_id
from starlette.types import ASGIApp, Receive, Scope, Send

HEADER: Final = "X-Request-ID"


def refuse_every_given_id(_given: str) -> bool:
    return False


class BindRequestId:
    """Plain ASGI, inside asgi-correlation-id's middleware, which sets the id it binds."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        with structlog.contextvars.bound_contextvars(request_id=correlation_id.get()):
            await self.app(scope, receive, send)
