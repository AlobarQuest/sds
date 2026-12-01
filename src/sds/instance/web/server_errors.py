"""The server-error alarm: an exception no other handler answers becomes a 500, one log line, and
one firing alert (rules 21 and 23).

`ServerErrorAlarm` is plain ASGI middleware, inside the request id's and outside FastAPI's own
handlers, so it sees only what they don't answer. It answers the exception itself and doesn't raise
it again, so nothing reaches Starlette's `ServerErrorMiddleware` or whatever serves the
application. That keeps the traceback, whose last line is the exception's text, out of every log:
this alarm never writes it, and nothing above it receives it.

- **Nothing the exception said leaves here.** Only its type's name goes in the log line and the
  alert. The body is the generic error shape with the request id, and doesn't name the type.
- **The key and the severity are the caller's,** from the route template (or "unmatched") and the
  exception's type name alone. The request id never goes in the key, so a cause that repeats is
  one open alert at alert-hub, and a retry of the send is a repeat there (rule 21).
- **The send can't change the response.** It runs after the response is sent, in a worker thread,
  because the sender blocks. A refused or couldn't-send answer, or a raise from the caller's setup
  or the sender, is logged with its reason and never reaches the caller.
- **Firing only.** The alarm never resolves an alert: how alerts are set up isn't settled.

When the response has already started, the status can't change: the alarm logs and alerts as
always, and sends nothing more, so the client sees the response end early.
"""

from dataclasses import dataclass
from typing import Final, Protocol

import structlog
from asgi_correlation_id import correlation_id
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from sds.instance.web.errors import INTERNAL_ERROR, INTERNAL_MESSAGE, error_body
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send as Sent
from sds.modules.alert_hub.answers import SendAnswer
from sds.modules.alert_hub.sender import AlertSender

UNMATCHED: Final = "unmatched"
# A method from outside is named only when it's one of these (rule 30); a route only takes these.
METHODS: Final = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
OTHER_METHOD: Final = "another method"

LOG = structlog.get_logger(__name__)


class ServerErrorSetup(Protocol):
    """How a server error's alert is set up, which the model hasn't settled, so the caller decides.

    Each is a function of the route template, or "unmatched", and the exception's type name alone.
    A key holds no time, counter, or request id.
    """

    def key(self, route: str, error_type: str) -> str: ...

    def severity(self, route: str, error_type: str) -> str: ...


@dataclass(frozen=True)
class ServerError:
    """What the alarm keeps of one: never the exception, its text, or its traceback."""

    method: str
    route: str
    error_type: str
    request_id: str | None


class ServerErrorAlarm:
    def __init__(self, app: ASGIApp, sender: AlertSender, setup: ServerErrorSetup) -> None:
        self.app = app
        self._sender = sender
        self._setup = setup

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
            # Not swallowed: answered below as a 500, a log line, and an alert. Only the type's
            # name is kept, and the rest is handled outside this block, so no traceback is at
            # hand when the line is logged.
            error_type = type(error).__name__
        if error_type is None:
            return
        fault = ServerError(_method(scope), _route(scope), error_type, correlation_id.get())
        LOG.error(
            "server error", method=fault.method, route=fault.route, error_type=fault.error_type
        )
        if not started:
            body = error_body(INTERNAL_ERROR, INTERNAL_MESSAGE)
            await JSONResponse(body, status_code=500)(scope, receive, send)
        await run_in_threadpool(self.alert, fault)

    def alert(self, fault: ServerError) -> None:
        """Send one firing alert for `fault`, and log what came of it. Raises nothing."""
        try:
            key, answer = self._send(fault)
        except Exception as error:
            # Not swallowed: logged below, by the error's type. The response is already sent,
            # so raising would reach only what serves the application, with the traceback.
            reason = f"the alert's setup or sender raised {type(error).__name__}"
        else:
            _log_answer(key, answer)
            return
        LOG.error("server error not alerted", route=fault.route, reason=reason)

    def _send(self, fault: ServerError) -> tuple[str, SendAnswer]:
        key = self._setup.key(fault.route, fault.error_type)
        severity = self._setup.severity(fault.route, fault.error_type)
        alert = Alert(
            key=key,
            severity=severity,
            status="firing",
            title=f"Server error: {fault.method} {fault.route} raised {fault.error_type}",
            message=(
                f"An unhandled {fault.error_type} answered {fault.method} {fault.route} with a "
                f"500 (request {fault.request_id}). Nothing the exception said is kept; the "
                "instance's log holds the line for that request id."
            ),
        )
        return key, self._sender.send(alert)


def _log_answer(key: str, answer: SendAnswer) -> None:
    if answer.answer is Sent.SENT:
        LOG.info("server error alerted", key=key, outcome=answer.outcome)
    else:
        LOG.error(
            "server error not alerted", key=key, answer=answer.answer.value, reason=answer.reason
        )


def _method(scope: Scope) -> str:
    method = scope.get("method")
    return method if method in METHODS else OTHER_METHOD


def _route(scope: Scope) -> str:
    """The matched route's template, never the path, so one route is one cause."""
    template = getattr(scope.get("route"), "path", None)
    return template if isinstance(template, str) and template else UNMATCHED
