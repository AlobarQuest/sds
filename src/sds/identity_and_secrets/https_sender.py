"""The real sender under the outbound guard: urllib, with no redirect and no proxy.

urllib's default opener follows a redirect, and reads a proxy from the environment; this one does
neither. Its headers are added as unredirected, so urllib never copies them to another request.
Every status is a reply, and a body past `LARGEST_BODY` is refused, not read.
"""

import urllib.error
import urllib.request
from collections.abc import Mapping
from typing import Final, Protocol

from sds.identity_and_secrets.outbound import Reply

LARGEST_BODY: Final = 16 * 1024 * 1024


class _Body(Protocol):
    def read(self, size: int, /) -> bytes: ...


class BodyTooLarge(Exception):
    """The reply's body runs past `LARGEST_BODY`."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # No new request: urllib then gives the redirect as an HTTPError, which becomes a reply.
        return None


def no_redirect_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


class HttpsSender:
    def __init__(self, opener: urllib.request.OpenerDirector) -> None:
        self._opener = opener

    def __call__(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout: float,
    ) -> Reply:
        request = urllib.request.Request(url, data=body, method=method)
        for name, value in headers.items():
            request.add_unredirected_header(name, value)
        try:
            with self._opener.open(request, timeout=timeout) as response:
                return Reply(response.status, _bounded(response))
        except urllib.error.HTTPError as error:
            # Not swallowed: an HTTP error status is a reply, and the caller reads its status.
            with error:
                return Reply(error.code, _bounded(error))


def https_sender() -> HttpsSender:
    return HttpsSender(no_redirect_opener())


def _bounded(body: _Body) -> bytes:
    read = body.read(LARGEST_BODY + 1)
    if len(read) > LARGEST_BODY:
        raise BodyTooLarge(f"the reply's body runs past {LARGEST_BODY} bytes")
    return read
