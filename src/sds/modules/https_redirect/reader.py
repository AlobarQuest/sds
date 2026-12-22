"""The HTTPS redirect reader: one plain-HTTP GET to a member's app's public host, for onboarding's
readiness checks (the Warden, 2026-12-18: every public domain is served over HTTPS, and plain HTTP
redirects to it; rules 19, 23, 30).

This is the one read SDS sends over plain HTTP, since what it checks is what plain HTTP gets. It
sends a GET for `/` to the host on port 80, with no credential, no cookie, and no body, follows no
redirect, goes through no proxy, and takes the reply's status and its `Location` header alone; the
body is never read. The host is judged by the outbound guard's shape first. Every other read SDS
sends goes through the outbound guard, over HTTPS alone. The timeout is one limit on the whole read
(`time_limit`), so a host that answers a byte at a time is no answer at the limit.

Passed is a redirect (301, 302, 307, or 308) whose `Location` is `https://` and exactly the same
host, with no user part, on HTTPS's own port. Any other reply is failed, with a reason that names
the status and never what the app wrote. A read that can't be made, no answer or a reply that isn't
HTTP, is couldn't check, naming the error's type alone.
"""

import http.client
import socket
from collections.abc import Callable, Mapping
from functools import partial
from typing import Final, Protocol
from urllib.parse import urlsplit

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.outbound import address, seconds
from sds.identity_and_secrets.time_limit import TimeLimit, shut

REDIRECT_CHECK: Final = "plain HTTP redirected to HTTPS"
HTTP_PORT: Final = 80
HTTPS_PORT: Final = 443
REDIRECTS: Final = frozenset({301, 302, 307, 308})
HEADERS: Final = {"User-Agent": "sds-https-redirect-reader/1"}


class _Reply(Protocol):
    status: int

    def getheader(self, name: str) -> str | None: ...


class _Connection(Protocol):
    sock: socket.socket

    def connect(self) -> None: ...
    def request(self, method: str, url: str, *, headers: Mapping[str, str]) -> None: ...
    def getresponse(self) -> _Reply: ...
    def close(self) -> None: ...


def read_redirect(
    host: str,
    *,
    timeout: float,
    connect: Callable[..., _Connection] = http.client.HTTPConnection,
) -> Result:
    """Whether plain HTTP to `host` is redirected to it over HTTPS. `connect` makes the
    connection; tests give a fake. A host not of the guard's shape raises `ValueError`."""
    host, path = address(host, "/")
    connection = connect(host, HTTP_PORT, timeout=seconds(timeout))
    limit = TimeLimit(timeout)

    def answered() -> tuple[int, str | None]:
        try:
            connection.connect()
            limit.stops(partial(shut, connection.sock))
            connection.request("GET", path, headers=HEADERS)
            reply = connection.getresponse()
            return reply.status, reply.getheader("Location")
        finally:
            connection.close()

    try:
        status, location = limit.run(answered)
    except (OSError, http.client.HTTPException) as error:
        # Not swallowed: couldn't check, naming the error's type alone, since its text can hold
        # what the app wrote. The caller reports it.
        why = f"plain HTTP got no answer: {type(error).__name__}"
        return Result(REDIRECT_CHECK, Answer.COULDNT_CHECK, why)
    if status in REDIRECTS and _is_https_on(host, location):
        return Result(REDIRECT_CHECK, Answer.PASSED)
    why = f"plain HTTP answered {status}, not a redirect to https://{host}"
    return Result(REDIRECT_CHECK, Answer.FAILED, why)


def _is_https_on(host: str, location: str | None) -> bool:
    """Whether `location` is `https://` and exactly `host`, or `host` on HTTPS's own port: no user
    part, and no backslash, which a browser reads as a slash and so as another host's end."""
    if location is None or "\\" in location:
        return False
    try:
        given = urlsplit(location)
    except ValueError:
        # Not swallowed: a `Location` that isn't a URL is no redirect to HTTPS, which False says.
        return False
    return given.scheme == "https" and given.netloc.lower() in {host, f"{host}:{HTTPS_PORT}"}
