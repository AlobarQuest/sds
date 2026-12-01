"""alert-hub's reply to one alert, checked before it's used (rule 30).

The replies are alert-hub's own, from its source at `35daeb4`:

- 202 `{"status": "accepted", "id", "outcome"}` (`src/ingest/pipeline.ts`, lines 241-245). A
  firing alert's outcome is created, reopened, or repeat; a resolved one's is resolved, or
  resolve_ignored with a null id (`src/engine/lifecycle.ts`, lines 4-8, 170-208). An id is a UUID
  (`lifecycle.ts`, line 147).
- 202 `{"status": "dropped", "reason": "budget"}` for an info alert past alert-hub's daily write
  budget (`pipeline.ts`, lines 186-196 and 229-233): alert-hub refused it.
- 400 `{"error": "invalid", "details": [...]}` and 413 `{"error": "too_large"}`: alert-hub
  refused it (`pipeline.ts`, lines 153 and 218; `src/ingest/routes.ts`, line 22).

Anything else is couldn't send: 401, 403, 429, a 5xx, any other status, or a body of another
shape. alert-hub's own text reaches a reason only scrubbed of the token and through `redacted`,
both before it's cut short, and only a little of it.
"""

import json
import re
from typing import Final

from sds.checks.secret_shapes import redacted
from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.values import SecretValue, scrub
from sds.modules.alert_hub.answers import Send, SendAnswer

ACCEPTED: Final = 202
INVALID: Final = 400
TOO_LARGE: Final = 413
OUTCOMES: Final = {
    "firing": frozenset({"created", "reopened", "repeat"}),
    "resolved": frozenset({"resolved", "resolve_ignored"}),
}
# The only outcome alert-hub gives with no alert's id.
WITHOUT_AN_ID: Final = "resolve_ignored"
ALERT_ID: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
COULDNT_SEND_STATUSES: Final = {
    401: "alert-hub answered 401: it doesn't accept the token",
    403: "alert-hub answered 403: it doesn't accept the token",
    429: "alert-hub answered 429: the sender is past its rate limit",
}
DETAILS_GIVEN: Final = 5
LONGEST_DETAIL: Final = 200


def answer_from(reply: Reply, status: str, severity: str, token: SecretValue) -> SendAnswer:
    """What alert-hub's reply to an alert sent with `status` and `severity` comes to. `token` is
    scrubbed from any of alert-hub's text the answer gives."""
    if reply.status in COULDNT_SEND_STATUSES:
        return _couldnt_send(COULDNT_SEND_STATUSES[reply.status])
    if reply.status not in {ACCEPTED, INVALID, TOO_LARGE}:
        return _couldnt_send(f"alert-hub answered {reply.status}")
    body = _object_from(reply.body)
    if body is None:
        return _couldnt_send(f"alert-hub's {reply.status} reply isn't a JSON object")
    if reply.status == INVALID:
        return _invalid(body, token)
    if reply.status == TOO_LARGE:
        if body.get("error") != "too_large":
            return _couldnt_send("alert-hub's 413 reply isn't one its source gives")
        return _refused("alert-hub refused the alert as too large")
    if body.get("status") == "dropped":
        return _dropped(body, severity)
    return _accepted(body, status)


def _accepted(body: dict[str, object], status: str) -> SendAnswer:
    if body.get("status") != "accepted":
        return _couldnt_send("alert-hub's 202 reply is neither accepted nor dropped")
    outcome = body.get("outcome")
    if not isinstance(outcome, str) or outcome not in OUTCOMES[status]:
        return _couldnt_send(f"alert-hub's outcome isn't one it gives for a {status} alert")
    alert_id = body.get("id", "missing")
    if outcome == WITHOUT_AN_ID:
        if alert_id is not None:
            return _couldnt_send(f"alert-hub gives no id with {WITHOUT_AN_ID}, and this has one")
        return SendAnswer(Send.SENT, outcome=outcome)
    if not isinstance(alert_id, str) or ALERT_ID.fullmatch(alert_id) is None:
        return _couldnt_send("alert-hub's id for the alert isn't a UUID")
    return SendAnswer(Send.SENT, outcome=outcome, alert_id=alert_id)


def _dropped(body: dict[str, object], severity: str) -> SendAnswer:
    if body.get("reason") != "budget" or severity != "info":
        return _couldnt_send("alert-hub dropped the alert for a reason its source doesn't give")
    return _refused("alert-hub dropped the info alert: its daily write budget is nearly used")


def _invalid(body: dict[str, object], token: SecretValue) -> SendAnswer:
    details = body.get("details")
    if body.get("error") != "invalid" or not isinstance(details, list):
        return _couldnt_send("alert-hub's 400 reply isn't one its source gives")
    if not all(isinstance(detail, str) for detail in details):
        return _couldnt_send("alert-hub's 400 reply gives details that aren't text")
    # Scrubbed and redacted whole, before the cut, so no part of a secret is left behind.
    given = "; ".join(
        redacted(scrub(detail, [token]))[:LONGEST_DETAIL] for detail in details[:DETAILS_GIVEN]
    )
    return _refused(f"alert-hub refused the alert as invalid: {given}")


def _object_from(body: bytes) -> dict[str, object] | None:
    try:
        parsed = json.loads(body, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        # Not swallowed: a body that isn't JSON, or nests too deep to read, is couldn't send,
        # which the caller gives.
        return None
    return parsed if isinstance(parsed, dict) else None


def _refuse_constant(constant: str) -> object:
    raise ValueError(f"{constant} isn't a JSON number")


def _refused(reason: str) -> SendAnswer:
    return SendAnswer(Send.REFUSED, reason=reason)


def _couldnt_send(reason: str) -> SendAnswer:
    return SendAnswer(Send.COULDNT_SEND, reason=reason)
