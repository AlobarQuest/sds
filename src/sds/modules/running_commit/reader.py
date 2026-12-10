"""The running-commit reader: one GET to a member's app, for the commit it reports it runs
(D-140, D-142; rules 19, 23, 25, 26).

The instance reaches into the app; the app never reaches the instance. The reader sends a GET to
the host and path its caller gives, with a permit for that method, host, and path alone, and takes
nothing from the app but the reply. The app holds no SDS secret, so the reader holds none and
sends none: every GET goes with no credential.

The outbound guard sends `https://` only, with no port. This is what the guard can send, not a
rule about the footprint's address: HTTPS for a public domain is on the model's not-settled list.

The read gives the commit the app reports, or couldn't check with a reason that names an error's
type, never the app's text. It doesn't compare the commit with any expected one: that comparison,
and waiting while a rolling deploy still shows the old commit, are the join's. The guard tries a
GET again on 502, 503, and 504 and on no answer; the read adds no tries of its own, and asking
again under rule 21's tries is its caller's.
"""

from typing import Final

from sds.identity_and_secrets.outbound import (
    HOST,
    PATH,
    NoAnswer,
    Outbound,
    Permit,
    Refused,
    seconds,
)
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.modules.running_commit.replies import answer_from

HEADERS: Final = {"Accept": "application/json", "User-Agent": "sds-running-commit-reader/1"}


def permit_for(host: str, path: str) -> Permit:
    def permit(method: str, asked_host: str, asked_path: str) -> bool:
        return method == "GET" and asked_host == host and asked_path == path

    return permit


class RunningCommitReader:
    def __init__(self, host: str, path: str, outbound: Outbound, *, timeout: float) -> None:
        if not isinstance(host, str) or HOST.fullmatch(host) is None:
            raise ValueError("a host is a lowercase DNS name, with no port")
        if not isinstance(path, str) or PATH.fullmatch(path) is None:
            raise ValueError("a path starts with / and holds only a URL path's characters")
        self._host = host
        self._path = path
        self._outbound = outbound
        self._timeout = seconds(timeout)
        self._permit = permit_for(host, path)

    def __repr__(self) -> str:
        return f"RunningCommitReader({self._host}{self._path})"

    def read(self) -> RunningCommitAnswer:
        """Send one GET to the app and give the commit it reports, or couldn't check."""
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
            )
        except (Refused, NoAnswer) as failure:
            # Not swallowed: the guard refused before sending, or the app gave no answer, which
            # is couldn't check with the guard's reason. The guard's reason names an error's type
            # and never its text.
            return RunningCommitAnswer(Report.COULDNT_CHECK, reason=str(failure))
        return answer_from(reply)
