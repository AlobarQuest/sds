"""The real sender under the outbound guard: urllib, with no redirect and no proxy.

urllib's default opener follows a redirect, and reads a proxy from the environment; this one does
neither. It sends to the URL the guard gives, over https, or over plain HTTP for a private host
(`private_hosts`), each with the same limit and caps. Plain HTTP goes to a host on this process's
own networks alone, and nothing is sent to any other. Its headers are added as unredirected, so
urllib never copies them to another request.
Every status is a reply, a redirect's with the address it names. A body past `LARGEST_BODY`, or past
the cap a caller gives, is refused, not read; a caller can ask for no more than `LARGEST_ASKED`. A
cap of 0 reads none of the body: the reply is its status, with no body. A request's own body that's
a `FileBody` goes out a piece at a time, its length said first.

The timeout is one limit on the whole request: the name's lookup, the connection, the headers, and
the body (`time_limit`). Past it the connection is shut and the sender raises `TimeoutError`.
"""

import http.client
import socket
import ssl
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from functools import partial
from typing import Any, Final, Protocol

from sds.identity_and_secrets.outbound import Body, FileBody, Reply
from sds.identity_and_secrets.time_limit import TimeLimit, shut

LARGEST_BODY: Final = 16 * 1024 * 1024
# The most a caller's own cap can be, since a body is held in memory: a commit's archive.
LARGEST_ASKED: Final = 144 * 1024 * 1024


class _Body(Protocol):
    def read(self, size: int, /) -> bytes: ...


class BodyTooLarge(Exception):
    """The reply's body runs past `LARGEST_BODY`, or the caller's own cap."""


class _PrivateConnection(http.client.HTTPConnection):
    """Plain HTTP, to a host on one of this process's own networks alone. A container's name that
    Docker doesn't know, such as one being deployed again, can be answered by the server's own DNS;
    an address past a gateway, public or private, is an `OSError` with nothing sent to it."""

    def connect(self) -> None:
        failure = OSError("the name has no address")
        found = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)
        for *_, address in found:
            connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                connection.settimeout(self.timeout)
                connection.setsockopt(socket.SOL_SOCKET, socket.SO_DONTROUTE, 1)
                connection.connect(address)
            except OSError as error:
                # Not swallowed: raised below, unless the name's next address answers.
                connection.close()
                failure = error
                continue
            self.sock = connection
            return
        raise failure


class _Request(urllib.request.Request):
    """A request that holds its limit, for the handler that opens its connection."""

    limit: TimeLimit


def _limited(
    request: urllib.request.Request, open_to: Callable[..., http.client.HTTPConnection]
) -> Any:
    """`open_to`, whose connection is opened where `request`'s limit can shut it."""

    def connected(host: str, **given: Any) -> http.client.HTTPConnection:
        connection = open_to(host, **given)
        connection.connect()
        if isinstance(request, _Request):
            request.limit.stops(partial(shut, connection.sock))
        return connection

    return connected


class _LimitedHttp(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_limited(req, _PrivateConnection), req)


class _LimitedHttps(urllib.request.HTTPSHandler):
    def __init__(self) -> None:
        self._tls = ssl.create_default_context()
        self._tls.set_alpn_protocols(["http/1.1"])
        super().__init__(context=self._tls)

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        opens = partial(http.client.HTTPSConnection, context=self._tls)
        return self.do_open(_limited(req, opens), req)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # No new request: urllib then gives the redirect as an HTTPError, which becomes a reply.
        return None


def no_redirect_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), _NoRedirect, _LimitedHttp, _LimitedHttps
    )


class HttpsSender:
    def __init__(self, opener: urllib.request.OpenerDirector) -> None:
        self._opener = opener

    def __call__(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: Body | None,
        timeout: float,
        largest_body: int = LARGEST_BODY,
    ) -> Reply:
        limit = TimeLimit(timeout)
        from_file = isinstance(body, FileBody)
        request = _Request(url, data=body.pieces() if from_file else body, method=method)
        request.limit = limit
        if from_file:
            # Without it urllib would send the pieces chunked, with no length.
            request.add_unredirected_header("Content-Length", str(body.size))
        for name, value in headers.items():
            request.add_unredirected_header(name, value)
        cap = min(largest_body, LARGEST_ASKED)
        return limit.run(lambda: self._reply(request, timeout, cap))

    def _reply(self, request: _Request, timeout: float, cap: int) -> Reply:
        try:
            with self._opener.open(request, timeout=timeout) as response:
                return Reply(response.status, _bounded(response, cap))
        except urllib.error.HTTPError as error:
            # Not swallowed: an HTTP error status is a reply, and the caller reads its status.
            with error:
                return Reply(error.code, _bounded(error, cap), error.headers.get("Location"))


def https_sender() -> HttpsSender:
    return HttpsSender(no_redirect_opener())


def _bounded(body: _Body, cap: int) -> bytes:
    if cap == 0:
        return b""
    read = body.read(cap + 1)
    if len(read) > cap:
        raise BodyTooLarge(f"the reply's body runs past {cap} bytes")
    return read
