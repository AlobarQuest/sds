"""The server error's answer: an exception no other handler answers becomes a 500 and one log line,
and is never raised on (rule 23).

`ServerErrorAnswer` is plain ASGI middleware, inside the request id's and outside FastAPI's own
handlers, so it sees only what they don't answer. It answers the exception itself and doesn't raise
it again, so nothing reaches Starlette's `ServerErrorMiddleware` or whatever serves the
application. That keeps the traceback, whose last line is the exception's text, out of every log:
this answer never writes it, and nothing above it receives it.

- **Nothing the exception said leaves here.** Only its type's name goes in the log line, with the
  method, from a closed set, and the route's template, never the path. The body is the generic
  error shape with the request id, unless `answer` makes another, and doesn't name the type.
- **`after`, when given, gets what's kept of the error** once the 500 is sent, or once sending it
  failed, so it can't change the response. It must raise nothing: what it raised would go on in
  place of the send's error. The instance's alarm sends its alert there, and its alert raises
  nothing.
- **`answer`, when given, makes the 500's body** from the request's scope, and gets nothing of the
  exception. Change Manager gives one, for a person's browser. It must raise nothing.
- **If the 500 itself can't be sent,** the send's own error is raised on to whatever serves the
  application, after `after` ran. It's raised after the exception is handled, so it isn't chained
  to it and holds none of its text.

When the response has already started, the status can't change: the answer logs as always, and
sends nothing more, so the client sees the response end early.

It imports nothing of the record, the modules, or SQLAlchemy, so Change Manager can mount it.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final

import structlog
from asgi_correlation_id import correlation_id
from fastapi.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from sds.instance.web.errors import INTERNAL_ERROR, INTERNAL_MESSAGE, error_body

UNMATCHED: Final = "unmatched"
# A method from outside is named only when it's one of these (rule 30); a route only takes these.
METHODS: Final = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
OTHER_METHOD: Final = "another method"

LOG = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ServerError:
    """What's kept of one: never the exception, its text, or its traceback."""

    method: str
    route: str
    error_type: str
    request_id: str | None


def error_in_json(_scope: Scope) -> Response:
    """The 500 in the one error shape."""
    return JSONResponse(error_body(INTERNAL_ERROR, INTERNAL_MESSAGE), status_code=500)


class ServerErrorAnswer:
    def __init__(
        self,
        app: ASGIApp,
        *,
        after: Callable[[ServerError], Awaitable[None]] | None = None,
        answer: Callable[[Scope], Response] = error_in_json,
    ) -> None:
        self.app = app
        self._after = after
        self._answer = answer

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def watched(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        error_type = None
        try:
            await self.app(scope, receive, watched)
        except Exception as error:
            # Not swallowed: answered below as a 500 and a log line. Only the type's name is kept,
            # and the rest is handled outside this block, so no traceback is at hand when the
            # line is logged.
            error_type = type(error).__name__
        if error_type is None:
            return
        fault = ServerError(_method(scope), _route(scope), error_type, correlation_id.get())
        LOG.error(
            "server error", method=fault.method, route=fault.route, error_type=fault.error_type
        )
        try:
            if not started:
                await self._answer(scope)(scope, receive, send)
        finally:
            if self._after is not None:
                await self._after(fault)


def _method(scope: Scope) -> str:
    """The request's method when it's one a route takes, or `OTHER_METHOD`."""
    method = scope.get("method")
    return method if method in METHODS else OTHER_METHOD


def _route(scope: Scope) -> str:
    """The matched route's template, never the path, so one route is one cause."""
    template = getattr(scope.get("route"), "path", None)
    return template if isinstance(template, str) and template else UNMATCHED
