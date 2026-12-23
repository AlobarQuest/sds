"""The outbound guard: one way out for a request that may hold a credential, except the Bitwarden
module's SDK, which makes its own (rules 23, 25, 30).

Before anything is sent, the caller's permit is asked about the method, the host, and the path,
and the path it's asked about is the one that is sent: dot segments resolved first, and a path
a server could resolve to something else refused. A credential goes only into the Authorization
header, and a second secret only into the header its caller names; a body that holds either value
is refused before anything is sent. A body too large to hold in memory is a `FileBody`, judged and
sent from its file a piece at a time; a value that crosses two pieces is found too. A redirect is
never followed, since following it would send the headers somewhere else: it raises `Redirected`,
a `NoAnswer` that holds its status and, as a secret, the address it named. An error names only the
exception's type, never its text, which can hold what was sent.

Every request goes over https, except one to the private host the guard is built with, if any: the
instance or the landlord, by its container's exact name, over plain HTTP at the port the code fixes
for it (`private_hosts`). Any other name that isn't a public one is refused, and everything else
here holds for a private host too.

A GET that meets a gateway error (502, 503, or 504), or gets no answer from the network (an
`OSError`, timeouts included), is tried again, at most `ATTEMPTS` times in all; it changes nothing,
so trying it again is safe (rule 21). Nothing else is tried again. The timeout is a limit on each
try as a whole, not on each read in it. A caller that needs less of a reply caps its body, and one
that needs only the status caps it at 0. The sender is injected: `https_sender` holds the real one.
"""

import hashlib
import math
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import IO, Final, Protocol
from urllib.parse import unquote, urlencode

from sds.identity_and_secrets.private_hosts import PrivateHost
from sds.identity_and_secrets.values import SecretValue, scrub

ATTEMPTS: Final = 3
RETRY_WAIT: Final = 2.0
GATEWAY_ERRORS: Final = frozenset({502, 503, 504})
REDIRECTS: Final = range(300, 400)
STATUSES: Final = range(100, 600)

METHOD: Final = re.compile(r"[A-Z]+")
HOST: Final = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
# RFC 3986's characters for a path, with each % starting an escape.
PATH: Final = re.compile(r"/(?:[A-Za-z0-9\-._~!$&'()*+,;=:@/]|%[0-9A-Fa-f]{2})*")
HEADER_NAME: Final = re.compile(r"[A-Za-z0-9-]+")
HEADER_VALUE: Final = re.compile(r"[\x20-\x7e]*")
DOT_SEGMENTS: Final = frozenset({".", ".."})
# The headers the guard sets or judges itself, in lowercase: a second secret never goes in one.
GUARDED_HEADERS: Final = frozenset({"authorization", "host", "user-agent"})
# The most bytes of a `FileBody` held at once.
PIECE: Final = 1024 * 1024

# Asked before any request, with the method, the host, and the path that would be sent.
type Permit = Callable[[str, str, str], bool]


@dataclass(frozen=True)
class Reply:
    """A redirect's `location` is the address it names, which can hold a secret, so it's left out
    of the repr."""

    status: int
    body: bytes
    location: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class HeaderSecret:
    """A second secret, sent as the whole value of the header `name` names."""

    name: str
    value: SecretValue


@dataclass(frozen=True)
class FileBody:
    """A body of `size` bytes of `file` from `start`, an open file that nothing else writes, read
    again from there each time and never held whole."""

    file: IO[bytes]
    size: int
    start: int = 0

    def pieces(self) -> Iterator[bytes]:
        """The body, a piece at a time. A file that ends before `size` raises `OSError`."""
        self.file.seek(self.start)
        left = self.size
        while left:
            piece = self.file.read(min(PIECE, left))
            if not piece:
                raise OSError("the body's file ended before its size")
            left -= len(piece)
            yield piece

    def sha256(self) -> bytes:
        """The body's SHA-256, its 32 bytes."""
        hashed = hashlib.sha256()
        for piece in self.pieces():
            hashed.update(piece)
        return hashed.digest()


type Body = bytes | FileBody


class Sender(Protocol):
    def __call__(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: Body | None,
        timeout: float,
        largest_body: int = ...,
        /,
    ) -> Reply:
        """Send once, with `body` if it's given, follow no redirect, and give any status as a
        reply. No answer within `timeout` seconds in all raises, and so does a reply whose body is
        past `largest_body` bytes, the sender's own cap when it isn't given; at 0 the body isn't
        read, and the reply's is empty."""
        ...


class Refused(PermissionError):
    """The request was never sent: the permit refused it, or its path can't be judged."""


class NoAnswer(Exception):
    """The request was sent and gave no reply that can be used."""


class Redirected(NoAnswer):
    """The reply was a redirect, which is never followed. `status` is its status, so a caller that
    counts any reply but 200 as an answer can match on this type and read the status. `location`
    is the address it named, if any, kept as a secret since it can hold one: a caller whose vendor
    answers with a redirect judges it, and sends a request of its own, with its own permit."""

    def __init__(self, status: int, location: str | None = None) -> None:
        super().__init__(f"the reply was a redirect ({status}), which is never followed")
        self.status = status
        # An empty or padded address is none: a redirect that names nothing is still a redirect.
        named = location if location and location == location.strip() else None
        self.location = None if named is None else SecretValue(named)


def address(host: object, path: object) -> tuple[str, str]:
    """`host` and `path`, if each fits the guard's shape. Anything else is refused with
    `ValueError`, which doesn't repeat either."""
    if type(host) is not str or HOST.fullmatch(host) is None:
        raise ValueError("a host is a lowercase DNS name, with no port")
    if type(path) is not str or PATH.fullmatch(path) is None:
        raise ValueError("a path starts with / and holds only a URL path's characters")
    return host, path


def get_permit_for(host: str, path: str) -> Permit:
    """A permit for a GET on `host` and `path` alone."""

    def permit(method: str, asked_host: str, asked_path: str) -> bool:
        return method == "GET" and asked_host == host and asked_path == path

    return permit


def without_dot_segments(path: str) -> str:
    """`path` with its `.` and `..` segments resolved, as RFC 3986 section 5.2.4 does."""
    segments = path.split("/")[1:]
    kept: list[str] = []
    for segment in segments:
        if segment == "..":
            if kept:
                kept.pop()
        elif segment != ".":
            kept.append(segment)
    if segments and segments[-1] in DOT_SEGMENTS:
        kept.append("")
    return "/" + "/".join(kept)


def seconds(timeout: object) -> float:
    """A timeout: a positive, finite number of seconds."""
    if isinstance(timeout, bool) or not isinstance(timeout, int | float):
        raise ValueError("a timeout is a positive number of seconds")
    if not 0 < timeout < math.inf:
        raise ValueError("a timeout is a positive number of seconds")
    return float(timeout)


class Outbound:
    def __init__(
        self,
        sender: Sender,
        *,
        sleep: Callable[[float], None],
        private: PrivateHost | None = None,
    ) -> None:
        if private is not None and type(private) is not PrivateHost:
            raise ValueError("the guard takes one private host, or none")
        self._sender = sender
        self._sleep = sleep
        self._private = private

    def send(
        self,
        method: str,
        host: str,
        path: str,
        *,
        query: Sequence[tuple[str, str]],
        headers: Mapping[str, str],
        permit: Permit,
        credential: SecretValue | None,
        body: Body | None,
        timeout: float,
        header_secret: HeaderSecret | None = None,
        largest_body: int | None = None,
    ) -> Reply:
        """Send one request, with `body` if it's given, if `permit` allows it, and give
        the reply. `header_secret` and `largest_body` alone have a default, none, so no caller
        without them changes. `largest_body` is the most bytes the reply's body may hold, the
        sender's own cap when it's none; at 0 the body isn't read, and the reply's is empty.

        Raises `Refused` before anything is sent, `ValueError` for headers, a second secret, a
        body, a timeout, or a cap of the wrong shape, and `NoAnswer` for a redirect (as
        `Redirected`, which holds its status), no answer, or a reply that isn't one.
        """
        held = [credential] if credential is not None else []
        if header_secret is not None:
            _judge_header_secret(header_secret, headers)
            held.append(header_secret.value)
        origin = self._origin(host)
        sent_path = _judged_path(method, host, path, permit, held)
        _judge_body(body, held)
        url = f"{origin}{sent_path}" + (f"?{urlencode(query)}" if query else "")
        timeout = seconds(timeout)
        cap = _cap(largest_body)
        all_headers = _headers(headers, credential, header_secret)
        attempts = ATTEMPTS if method == "GET" else 1
        failure = NoAnswer("the request was never sent")
        for attempt in range(attempts):
            if attempt:
                self._sleep(RETRY_WAIT)
            try:
                reply = self._sender(method, url, all_headers, body, timeout, *cap)
            except OSError as error:
                # Not swallowed: the network gave no answer, which a GET tries again. The caller
                # gets NoAnswer, naming the error's type only, since its text can hold what was
                # sent. Nothing here logs.
                failure = NoAnswer(f"the request got no answer: {type(error).__name__}")
                continue
            except Exception as error:
                # Not swallowed, as above, but not tried again: it isn't the network's failure.
                raise NoAnswer(f"the request got no answer: {type(error).__name__}") from None
            reply = _checked(reply)
            if reply.status not in GATEWAY_ERRORS or attempt == attempts - 1:
                return reply
        raise failure from None

    def _origin(self, host: object) -> str:
        """The scheme and the host to send to: plain HTTP for the private host alone."""
        if self._private is not None and host == self._private.name:
            return self._private.origin
        if not isinstance(host, str) or HOST.fullmatch(host) is None:
            raise Refused("a host is a lowercase DNS name, with no port, or the private host")
        return f"https://{host}"


def _cap(largest_body: object) -> tuple[int, ...]:
    """The cap to give the sender, or nothing, so that its own holds."""
    if largest_body is None:
        return ()
    if type(largest_body) is not int or largest_body < 0:
        raise ValueError("the most a reply's body may hold is a whole number of bytes")
    return (largest_body,)


def _checked(reply: object) -> Reply:
    """The sender's reply, if it's one this guard passes on. A redirect never is."""
    if not isinstance(reply, Reply) or type(reply.status) is not int:
        raise NoAnswer("the sender's reply wasn't a reply")
    if reply.status not in STATUSES:
        raise NoAnswer(f"the reply's status {reply.status} isn't an HTTP status")
    if reply.status in REDIRECTS:
        raise Redirected(reply.status, reply.location)
    return reply


def _judged_path(method: str, host: str, path: str, permit: Permit, held: list[SecretValue]) -> str:
    """The path to send, once the permit allows it. Any doubt refuses, naming no value held."""
    if not isinstance(method, str) or METHOD.fullmatch(method) is None:
        raise Refused("a method is uppercase letters")
    if not isinstance(path, str) or PATH.fullmatch(path) is None:
        raise Refused("a path starts with / and holds only a URL path's characters")
    resolved = without_dot_segments(path)
    # A server that decodes an escaped dot or slash could resolve the path to another one.
    if DOT_SEGMENTS & set(unquote(resolved).split("/")):
        raise Refused("an escaped dot segment could leave the path the permit was asked about")
    if permit(method, host, resolved) is not True:
        raise Refused(scrub(f"the permit refuses {method} {host}{resolved}", held))
    return resolved


def _judge_header_secret(header_secret: object, headers: Mapping[str, str]) -> None:
    """Refuses a second secret that isn't one, or whose header the guard sets or `headers` also
    holds, in any case, naming the header but never the value."""
    if type(header_secret) is not HeaderSecret:
        raise ValueError("a second secret is a HeaderSecret: a header's name and a secret's value")
    name = header_secret.name
    if not isinstance(name, str) or HEADER_NAME.fullmatch(name) is None:
        raise ValueError(f"a second secret's header name {name!r} holds characters a header can't")
    if name.lower() in GUARDED_HEADERS:
        raise ValueError(f"a second secret never goes in the {name} header, which the guard owns")
    if any(given.lower() == name.lower() for given in headers):
        raise ValueError(f"the {name} header is given as text and as a second secret")
    if type(header_secret.value) is not SecretValue:
        raise ValueError(f"the {name} header's second secret isn't a secret's value")
    if HEADER_VALUE.fullmatch(header_secret.value.reveal()) is None:
        raise ValueError(f"the {name} header's second secret holds characters a header can't")


def _judge_body(body: Body | None, held: list[SecretValue]) -> None:
    """Refuses a body that isn't bytes or a `FileBody`, that can't be read, or that holds a held
    secret's value, naming no value."""
    if body is None:
        return
    if type(body) is not bytes and type(body) is not FileBody:
        raise ValueError("a body is bytes, a file's, or none")
    values = [secret.reveal().encode(errors="surrogatepass") for secret in held]
    try:
        holds_one = _holds_any(body.pieces() if isinstance(body, FileBody) else [body], values)
    except OSError as error:
        raise Refused(f"the body's file can't be read: {type(error).__name__}") from None
    if holds_one:
        raise Refused("the body holds a secret's value, which goes only in its own header")


def _holds_any(pieces: Iterable[bytes], values: list[bytes]) -> bool:
    """Whether the pieces, end to end, hold any of `values`."""
    # The end of what's been read that could start a value the next piece finishes.
    overlap = max((len(value) for value in values), default=1) - 1
    end = b""
    for piece in pieces:
        joined = end + piece
        if any(value in joined for value in values):
            return True
        end = joined[len(joined) - min(overlap, len(joined)) :]
    return False


def _headers(
    headers: Mapping[str, str], credential: SecretValue | None, header_secret: HeaderSecret | None
) -> dict[str, str]:
    """`headers` with the credential and a judged second secret added. A header that could add
    another is refused."""
    if not any(name.lower() == "user-agent" for name in headers):
        raise ValueError("a request names who sends it, in its User-Agent header")
    for name, value in headers.items():
        if name.lower() == "authorization":
            raise ValueError("a credential is given as `credential`, never as a header's text")
        if name.lower() == "host":
            raise ValueError("the host is the one the permit allows, never a header's text")
        if HEADER_NAME.fullmatch(name) is None or HEADER_VALUE.fullmatch(value) is None:
            raise ValueError(f"the {name!r} header holds characters a header can't")
    sent = dict(headers)
    if credential is not None:
        if HEADER_VALUE.fullmatch(credential.reveal()) is None:
            raise ValueError("the credential holds characters a header can't")
        sent["Authorization"] = f"Bearer {credential.reveal()}"
    if header_secret is not None:
        sent[header_secret.name] = header_secret.value.reveal()
    return sent
