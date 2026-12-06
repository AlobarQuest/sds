"""The server-error alarm: the server error's answer, a 500 and one log line, with one firing alert
added (rules 21 and 23).

`ServerErrorAlarm` builds `server_error_answer.ServerErrorAnswer` around the application and sends
its alert from the answer's `after`. The answer's module says where it sits, what it keeps of the
exception, and what happens when the 500 can't be sent or the response has already started; here
is what the alert adds.

- **Nothing the exception said leaves here.** Only its type's name goes in the alert.
- **The key and the severity are the caller's,** from the route template (or "unmatched") and the
  exception's type name alone. The request id never goes in the key, so a cause that repeats is
  one open alert at alert-hub, and a retry of the send is a repeat there (rule 21).
- **The send can't change the response.** It runs after the response is sent, because the sender
  blocks, on the alarm's own few threads, never on the threads that run the routes: a burst of
  errors while alert-hub is slow waits for those threads and leaves health answering. A refused
  or couldn't-send answer, or a raise from the caller's setup or the sender, is logged with its
  reason and never reaches the caller. The failing request's call waits for its alert, so a
  burst queues there, with no bound but the server's own on requests.
- **If the 500 itself can't be sent,** the alert still goes before the send's own error is raised
  on.
- **When the response has already started,** the alarm still alerts.
- **Firing only.** The alarm never resolves an alert: how alerts are set up isn't settled.

The alarm runs on asyncio's loop, which Starlette's servers use.
"""

import asyncio
import contextvars
from concurrent.futures import ThreadPoolExecutor
from typing import Final, Protocol

import structlog
from starlette.types import ASGIApp, Receive, Scope, Send

from sds.instance.web.server_error_answer import ServerError, ServerErrorAnswer
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send as Sent
from sds.modules.alert_hub.answers import SendAnswer
from sds.modules.alert_hub.sender import AlertSender

ALERT_THREADS: Final = 2

LOG = structlog.get_logger(__name__)


class ServerErrorSetup(Protocol):
    """How a server error's alert is set up, which the model hasn't settled, so the caller decides.

    Each is a function of the route template, or "unmatched", and the exception's type name alone.
    A key holds no time, counter, or request id.
    """

    def key(self, route: str, error_type: str) -> str: ...

    def severity(self, route: str, error_type: str) -> str: ...


class ServerErrorAlarm:
    """The server error's answer, with an alert sent for each error once the answer is sent."""

    def __init__(self, app: ASGIApp, sender: AlertSender, setup: ServerErrorSetup) -> None:
        self._answer = ServerErrorAnswer(app, after=self._alert_apart)
        self._sender = sender
        self._setup = setup
        self._threads = ThreadPoolExecutor(ALERT_THREADS, thread_name_prefix="server-error-alert")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._answer(scope, receive, send)

    async def _alert_apart(self, fault: ServerError) -> None:
        """`alert` on the alarm's threads, with this request's context, so its lines hold the
        request id."""
        context = contextvars.copy_context()
        loop = asyncio.get_running_loop()

        def alert_in_context() -> None:
            context.run(self.alert, fault)

        await loop.run_in_executor(self._threads, alert_in_context)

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
