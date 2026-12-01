"""The alert sender: one alert at a time, to one alert-hub, over the outbound guard (rule 25).

It sends only a POST to alert-hub's ingest path, `/v1/alerts` (`src/ingest/routes.ts`, line 31, at
`35daeb4`), on the host its caller gives, with a permit for that method, host, and path alone. It
has no read, no list, and no other route. The token goes only into the Authorization header, and
is scrubbed from every reason.

Each send is sent, refused, or couldn't send, and raises nothing for alert-hub being down.

A send can be repeated without harm, as alert-hub's source at `35daeb4` shows
(`src/engine/lifecycle.ts`): a firing alert sent again while it's open is counted as a repeat of
the same alert and notifies no one (lines 178-188, a concurrent pair included), and a resolved
alert sent again finds no open alert and is ignored (lines 197-206). One edge: if a person closed
the alert between the two sends, the second opens a new alert and notifies (lines 119, 135-169).
That reports a condition that still holds, so it adds no wrong fact. The sender never sends twice
itself: the guard never tries a POST again, so a retry is its caller's choice.
"""

from dataclasses import replace
from typing import Final

from sds.identity_and_secrets.outbound import HOST, NoAnswer, Outbound, Permit, Refused, seconds
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.modules.alert_hub.alert import Alert, Unsendable, body_of
from sds.modules.alert_hub.answers import Send, SendAnswer
from sds.modules.alert_hub.replies import answer_from

INGEST_PATH: Final = "/v1/alerts"
HEADERS: Final = {"Content-Type": "application/json", "User-Agent": "sds-alert-sender/1"}


def permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == INGEST_PATH

    return permit


class AlertSender:
    def __init__(
        self, host: str, token: SecretValue, outbound: Outbound, *, timeout: float
    ) -> None:
        if not isinstance(host, str) or HOST.fullmatch(host) is None:
            raise ValueError("a host is a lowercase DNS name, with no port")
        if not isinstance(token, SecretValue):
            raise ValueError("a sender takes its token as a secret's value")
        self._host = host
        self._token = token
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._permit = permit_for(host)

    def __repr__(self) -> str:
        return f"AlertSender({self._host})"

    def send(self, alert: Alert) -> SendAnswer:
        """Send `alert` once, if it fits alert-hub's limits and holds no secret, and give what
        came of it."""
        answer = self._send(alert)
        return replace(answer, reason=scrub(answer.reason, [self._token]))

    def _send(self, alert: Alert) -> SendAnswer:
        try:
            body = body_of(alert, self._token)
        except Unsendable as refusal:
            # Not swallowed: an alert that doesn't fit is the refused answer, with the reason.
            return SendAnswer(Send.REFUSED, reason=str(refusal))
        try:
            reply = self._outbound.send(
                "POST",
                self._host,
                INGEST_PATH,
                query=(),
                headers=HEADERS,
                permit=self._permit,
                credential=self._token,
                body=body,
                timeout=self._timeout,
            )
        except (Refused, ValueError) as refusal:
            # Not swallowed: the guard refused before sending, which is the refused answer.
            return SendAnswer(Send.REFUSED, reason=str(refusal))
        except NoAnswer as failure:
            # Not swallowed: no answer is couldn't send, with the guard's reason.
            return SendAnswer(Send.COULDNT_SEND, reason=str(failure))
        return answer_from(reply, alert.status, alert.severity, self._token)
