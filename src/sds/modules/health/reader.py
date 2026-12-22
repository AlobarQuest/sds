"""The health reader: one GET to the address where a member's app answers its health check
(D-154; rules 19, 23, 25, 26).

Release asks it before the merge, and Watch and report after the set time, each through the health
call (`call`), so an app that was already failing can be told from one the change broke. The
health station (`station.HealthStation`) builds a reader for each call's host and path, and the
wiring builds the station. The rollback and the hold after a failed check come in
later pieces.

The reader sends a GET to the host and path its caller gives, with a permit for that method, host,
and path alone, through the outbound guard. The app holds no SDS secret, so the reader holds none
and sends none: every GET goes with no credential. The reply's status is the answer, as
`replies` judges it; a redirect, which the guard never follows, is a status too, so it's failed.
The guard refusing before sending, or the app giving no answer, is couldn't check, with the
guard's reason, which names an error's type and never the app's text. The reply's body is never
read, whatever its length, so nothing the app sends after its headers can hold the read or fail it.

The guard tries a GET again on 502, 503, and 504 and on no answer; the read adds no tries of its
own, and asking again under rule 21's tries is its caller's.
"""

from typing import Final

from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import (
    NoAnswer,
    Outbound,
    Redirected,
    Refused,
    address,
    get_permit_for,
    seconds,
)
from sds.modules.health.answers import HealthAnswer
from sds.modules.health.replies import answer_for

HEADERS: Final = {"User-Agent": "sds-health-reader/1"}


class HealthReader:
    def __init__(self, host: str, path: str, outbound: Outbound, *, timeout: float) -> None:
        self._host, self._path = address(host, path)
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._permit = get_permit_for(self._host, self._path)

    def __repr__(self) -> str:
        return f"HealthReader({self._host}{self._path})"

    def read(self) -> HealthAnswer:
        """Send one GET to the app and give passed, failed, or couldn't check."""
        try:
            reply = self._outbound.send(
                "GET",
                self._host,
                self._path,
                query=(),
                headers=HEADERS,
                permit=self._permit,
                credential=None,
                body=None,
                timeout=self._timeout,
                largest_body=0,
            )
        except Redirected as redirect:
            # Not swallowed: a redirect is the app's reply, and any reply but 200 fails.
            return answer_for(redirect.status)
        except (Refused, NoAnswer) as failure:
            # Not swallowed: the guard refused before sending, or the app gave no answer, which
            # is couldn't check with the guard's reason. The guard's reason names an error's type
            # and never its text.
            return HealthAnswer(Answer.COULDNT_CHECK, reason=str(failure))
        return answer_for(reply.status)
