"""The real sender under the outbound guard: urllib, with no redirect and no proxy.

urllib's default opener follows a redirect, and reads a proxy from the environment; this one does
neither. Its headers are added as unredirected, so urllib never copies them to another request.
Every status is a reply, and a body past `LARGEST_BODY`, or past the smaller cap a caller gives, is
refused, not read. A cap of 0 reads none of the body: the reply is its status, with no body.

The timeout is one limit on the whole request: the name's lookup, the connection, the headers, and
the body (`time_limit`). Past it the connection is shut and the sender raises `TimeoutError`.
"""

import http.client
import ssl
import urllib.error
import urllib.request
from collections.abc import Mapping
from functools import partial
from typing import Any, Final, Protocol

from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.time_limit import TimeLimit, shut

LARGEST_BODY: Final = 16 * 1024 * 1024


class _Body(Protocol):
    def read(self, size: int, /) -> bytes: ...


class BodyTooLarge(Exception):
    """The reply's body runs past `LARGEST_BODY`, or the caller's smaller cap."""


class _Request(urllib.request.Request):
    """A request that holds its limit, for the handler that opens its connection."""

    limit: TimeLimit


class _LimitedHttps(urllib.request.HTTPSHandler):
    """Opens each connection where its request's limit can shut it."""

    def __init__(self) -> None:
        self._tls = ssl.create_default_context()
        self._tls.set_alpn_protocols(["http/1.1"])
        super().__init__(context=self._tls)

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        def connected(host: str, **given: Any) -> http.client.HTTPSConnection:
            connection = http.client.HTTPSConnection(host, context=self._tls, **given)
            connection.connect()
            if isinstance(req, _Request):
                req.limit.stops(partial(shut, connection.sock))
            return connection

        return self.do_open(connected, req)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # No new request: urllib then gives the redirect as an HTTPError, which becomes a reply.
        return None


def no_redirect_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect, _LimitedHttps)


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
        largest_body: int = LARGEST_BODY,
    ) -> Reply:
        limit = TimeLimit(timeout)
        request = _Request(url, data=body, method=method)
        request.limit = limit
        for name, value in headers.items():
            request.add_unredirected_header(name, value)
        cap = min(largest_body, LARGEST_BODY)
        return limit.run(lambda: self._reply(request, timeout, cap))

    def _reply(self, request: _Request, timeout: float, cap: int) -> Reply:
        try:
            with self._opener.open(request, timeout=timeout) as response:
                return Reply(response.status, _bounded(response, cap))
        except urllib.error.HTTPError as error:
            # Not swallowed: an HTTP error status is a reply, and the caller reads its status.
            with error:
                return Reply(error.code, _bounded(error, cap))


def https_sender() -> HttpsSender:
    return HttpsSender(no_redirect_opener())


def _bounded(body: _Body, cap: int) -> bytes:
    if cap == 0:
        return b""
    read = body.read(cap + 1)
    if len(read) > cap:
        raise BodyTooLarge(f"the reply's body runs past {cap} bytes")
    return read
