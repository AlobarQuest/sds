"""The outbound guard: one way out for a request that may hold a credential, except the Bitwarden
module's SDK, which makes its own (rules 23, 25, 30).

Before anything is sent, the caller's permit is asked about the method, the host, and the path,
and the path it's asked about is the one that is sent: dot segments resolved first, and a path
a server could resolve to something else refused. A credential goes only into the Authorization
header, and a body that holds its value is refused before anything is sent. A redirect is never
followed, since following it would send the header somewhere else. An error names only the
exception's type, never its text, which can hold what was sent.

A GET that meets a gateway error (502, 503, or 504), or gets no answer from the network (an
`OSError`, timeouts included), is tried again, at most `ATTEMPTS` times in all; it changes nothing,
so trying it again is safe (rule 21). Nothing else is tried again. The sender is injected:
`https_sender` holds the real one.
"""

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Protocol
from urllib.parse import unquote, urlencode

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

# Asked before any request, with the method, the host, and the path that would be sent.
type Permit = Callable[[str, str, str], bool]


@dataclass(frozen=True)
class Reply:
    status: int
    body: bytes


class Sender(Protocol):
    def __call__(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout: float,
    ) -> Reply:
        """Send once, with `body` if it's given, follow no redirect, and give any status as a
        reply. No answer raises."""
        ...


class Refused(PermissionError):
    """The request was never sent: the permit refused it, or its path can't be judged."""


class NoAnswer(Exception):
    """The request was sent and gave no reply that can be used."""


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
    def __init__(self, sender: Sender, *, sleep: Callable[[float], None]) -> None:
        self._sender = sender
        self._sleep = sleep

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
        body: bytes | None,
        timeout: float,
    ) -> Reply:
        """Send one request over https, with `body` if it's given, if `permit` allows it, and give
        the reply.

        Raises `Refused` before anything is sent, `ValueError` for headers, a body, or a timeout
        of the wrong shape, and `NoAnswer` for a redirect, no answer, or a reply that isn't one.
        """
        held = [credential] if credential is not None else []
        sent_path = _judged_path(method, host, path, permit, held)
        _judge_body(body, credential)
        url = f"https://{host}{sent_path}" + (f"?{urlencode(query)}" if query else "")
        timeout = seconds(timeout)
        all_headers = _headers(headers, credential)
        attempts = ATTEMPTS if method == "GET" else 1
        failure = NoAnswer("the request was never sent")
        for attempt in range(attempts):
            if attempt:
                self._sleep(RETRY_WAIT)
            try:
                reply = self._sender(method, url, all_headers, body, timeout)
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


def _checked(reply: object) -> Reply:
    """The sender's reply, if it's one this guard passes on. A redirect never is."""
    if not isinstance(reply, Reply) or type(reply.status) is not int:
        raise NoAnswer("the sender's reply wasn't a reply")
    if reply.status not in STATUSES:
        raise NoAnswer(f"the reply's status {reply.status} isn't an HTTP status")
    if reply.status in REDIRECTS:
        raise NoAnswer(f"the reply was a redirect ({reply.status}), which is never followed")
    return reply


def _judged_path(method: str, host: str, path: str, permit: Permit, held: list[SecretValue]) -> str:
    """The path to send, once the permit allows it. Any doubt refuses, naming no value held."""
    if not isinstance(method, str) or METHOD.fullmatch(method) is None:
        raise Refused("a method is uppercase letters")
    if not isinstance(host, str) or HOST.fullmatch(host) is None:
        raise Refused("a host is a lowercase DNS name, with no port")
    if not isinstance(path, str) or PATH.fullmatch(path) is None:
        raise Refused("a path starts with / and holds only a URL path's characters")
    resolved = without_dot_segments(path)
    # A server that decodes an escaped dot or slash could resolve the path to another one.
    if DOT_SEGMENTS & set(unquote(resolved).split("/")):
        raise Refused("an escaped dot segment could leave the path the permit was asked about")
    if permit(method, host, resolved) is not True:
        raise Refused(scrub(f"the permit refuses {method} {host}{resolved}", held))
    return resolved


def _judge_body(body: bytes | None, credential: SecretValue | None) -> None:
    """Refuses a body that isn't bytes, or that holds the credential's value, naming no value."""
    if body is not None and type(body) is not bytes:
        raise ValueError("a body is bytes, or none")
    held = credential.reveal().encode(errors="surrogatepass") if credential is not None else None
    if body is not None and held is not None and held in body:
        raise Refused("the body holds the credential's value, which goes only in its header")


def _headers(headers: Mapping[str, str], credential: SecretValue | None) -> dict[str, str]:
    """`headers` with the credential added. A header that could add another is refused."""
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
    return sent
