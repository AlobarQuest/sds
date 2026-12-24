"""One alert, and its checks before it's sent (rules 21, 23, and 30).

The sets and limits are alert-hub's own, from its source at `35daeb4`, `src/ingest/validate.ts`:
a key is 1 to 200 of `[A-Za-z0-9._:/-]` (lines 6-7, 11, 90), a severity and a status are from its
two sets (lines 8-9), a title is 1 to 200 characters with no space around it (lines 12, 101-103), a
message is at most 4000 characters (line 13), and the whole body at most 16384 bytes (line 3).
alert-hub counts a string's length as JavaScript does, a character past U+FFFF as two, and so
does this.

Only an alert is sent, never a notice: alert-hub stores and delivers every notice it's sent, so a
notice sent again is delivered again (`src/engine/lifecycle.ts`, lines 222-254), and a retry of one
isn't safe (rule 21).

A key holds no time or counter, so the same condition always has the same key, except for one stated
segment. A held change (rule 21) and an exposed credential SDS can't rotate (rule 24) are each
raised to the Warden again after a set time, so the key may end in one raised-again segment,
`:r<n>`, where n is a whole number from 1 with no leading zero; `raised_again` writes it. A first
raise has no segment. A key's segments are split by `:`, and a segment is matched whole: one that is
`r` followed by digits or by nothing reads as a raised-again segment, wherever it stands. Only the
one well-formed segment at the key's end is taken; any other, such as a bare `:r`, `:r0`, `:r01`,
one that isn't last, or a second one, is refused by name. A segment that only starts with `r` and a
digit, such as `:r2d2`, is part of a name. A shape can't tell a counter from a name's own number, so
the check refuses, in the key without its raised-again segment, what a time or a counter usually
looks like: a run of four digits or more (a year, a date, an epoch, a large count) and a clock time.

No reason here repeats a field's text: a reason names the field and what's wrong with it.
"""

import json
import re
from dataclasses import dataclass
from typing import Final

from sds.checks.secret_shapes import kinds_in, redacted
from sds.identity_and_secrets.values import SecretValue

KEY: Final = re.compile(r"[A-Za-z0-9._:/-]{1,200}")
TIME_OR_COUNTER: Final = re.compile(r"[0-9]{4,}|[0-9]:[0-9]")
RAISED_AGAIN: Final = re.compile(r":r[1-9][0-9]*\Z")
# A whole segment that reads as a raised-again segment, well formed or not, anywhere in a key.
LIKE_RAISED_AGAIN: Final = re.compile(r"(?:\A|:)r[0-9]*(?=:|\Z)")
SEVERITIES: Final = frozenset({"critical", "warning", "info"})
FIRING: Final = "firing"
RESOLVED: Final = "resolved"
STATUSES: Final = frozenset({FIRING, RESOLVED})
LONGEST_TITLE: Final = 200
LONGEST_MESSAGE: Final = 4000
LARGEST_BODY: Final = 16384
SCREENED: Final = ("kind", "key", "title", "message")
# What JavaScript's `trim()` removes, which alert-hub uses on a title: its white space and line
# ends. Python's `strip()` removes a different set.
TRIMMED: Final = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009"
    "\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)


@dataclass(frozen=True)
class Alert:
    """A keyed alert, firing or resolved. Its fields are checked when it's sent, not here, so
    that a field that doesn't fit gives the refused answer."""

    key: str
    severity: str
    status: str
    title: str
    message: str
    kind: str = "alert"


def raised_again(key: str, count: int | None) -> str:
    """`key` ended in the raised-again segment for `count`, the times what it's about has been
    raised again. A count of 0 or None leaves the key as it is."""
    if count is None:
        return key
    if type(count) is not int or count < 0:
        raise ValueError("a raised-again count is a whole number from 0")
    return f"{key}:r{count}" if count else key


class Unsendable(Exception):
    """The alert can't be sent as it is. The message names what's wrong, never a field's text."""


def body_of(alert: object, token: SecretValue) -> bytes:
    """The JSON body alert-hub's ingest accepts for `alert`, once every check passes."""
    if not isinstance(alert, Alert):
        raise Unsendable("the sender sends an Alert")
    fields = {
        "kind": alert.kind,
        "key": alert.key,
        "severity": alert.severity,
        "status": alert.status,
        "title": alert.title,
        "message": alert.message,
    }
    for name, value in fields.items():
        if not isinstance(value, str):
            raise Unsendable(f"the alert's {name} isn't text")
    _screen(fields, token)
    _check_fields(alert)
    # ASCII only: a character JSON escapes is counted at its escaped size, as it's sent.
    body = json.dumps(fields, ensure_ascii=True).encode("ascii")
    if len(body) > LARGEST_BODY:
        raise Unsendable(f"the alert's body is {len(body)} bytes; alert-hub takes {LARGEST_BODY}")
    return body


def _screen(fields: dict[str, str], token: SecretValue) -> None:
    """Refuses a kind, key, title, or message that holds a secret's shape or the token's
    value."""
    for name in SCREENED:
        kinds = kinds_in(fields[name])
        if kinds:
            raise Unsendable(
                redacted(f"the alert's {name} holds a secret's shape: {', '.join(kinds)}")
            )
        if token.reveal() in fields[name]:
            raise Unsendable(f"the alert's {name} holds the token's value")


def _check_fields(alert: Alert) -> None:
    if alert.kind == "notice":
        raise Unsendable(
            "the sender sends no notice: alert-hub delivers a notice sent again, so a retry of "
            "one isn't safe"
        )
    if alert.kind != "alert":
        raise Unsendable("the alert's kind is alert")
    if KEY.fullmatch(alert.key) is None:
        raise Unsendable("a key is 1 to 200 letters, digits, and . _ : / -")
    named = RAISED_AGAIN.sub("", alert.key, count=1)
    if LIKE_RAISED_AGAIN.search(named):
        raise Unsendable(
            "a key ends in at most one raised-again segment, :r and a whole number from 1 with no "
            "leading zero"
        )
    if TIME_OR_COUNTER.search(named):
        raise Unsendable("a key holds no time or a counter: no run of four digits, no clock time")
    if alert.severity not in SEVERITIES:
        raise Unsendable(f"a severity is one of {', '.join(sorted(SEVERITIES))}")
    if alert.status not in STATUSES:
        raise Unsendable(f"a status is one of {', '.join(sorted(STATUSES))}")
    if alert.title != alert.title.strip(TRIMMED) or not 1 <= _length(alert.title) <= LONGEST_TITLE:
        raise Unsendable(f"a title is 1 to {LONGEST_TITLE} characters, with no space around it")
    if _length(alert.message) > LONGEST_MESSAGE:
        raise Unsendable(f"a message is at most {LONGEST_MESSAGE} characters")


def _length(text: str) -> int:
    """`text`'s length as JavaScript counts it: a character past U+FFFF counts as two."""
    return len(text.encode("utf-16-le", errors="surrogatepass")) // 2
