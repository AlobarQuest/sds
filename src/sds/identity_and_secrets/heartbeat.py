"""A heartbeat to the self-hosted Healthchecks, whose alerts reach the Warden when the part that
sends it can't raise one itself. The landlord and the instance each send one through this. At each
beat: success when the health it's given passed, the failure signal when it failed, and nothing when
it couldn't check, since silence alerts too. A beat may have a body, text that holds no secret,
which Healthchecks shows beside it.

Its address is a secret, since whoever has it can send a false heartbeat. It's a placed file, read
at each beat, whose whole text is the check's https ping address with no query or closing slash. The
address never appears in a log line, an error, or a reply. With no file placed, nothing is sent, and
the log and `set_up` say it isn't set up.

A send that fails is logged, and the next beat sends again (rule 21). Healthchecks' reply is checked
(rule 30): it can answer 200 to an address it doesn't know, with a body that isn't `OK`.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Final, Protocol

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.address_characters import HTTPS_SCHEME
from sds.identity_and_secrets.outbound import HOST, NoAnswer, Outbound
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.store import Read

ADDRESS: Final = re.compile(
    rf"{HTTPS_SCHEME}(?P<host>{HOST.pattern})(?P<path>(?:/[A-Za-z0-9_-]+)+)"
)
FAILURE: Final = "/fail"
TIMEOUT: Final = 10.0
TAKEN: Final = b"OK"
LARGEST_REPLY: Final = 1024
TEXT: Final = {"Content-Type": "text/plain; charset=utf-8"}
NOT_AN_ADDRESS: Final = "it isn't an https address of a host and a plain path"


class Logs(Protocol):
    """Writes one log line: what happened, and fields that hold no secret."""

    def __call__(self, event: str, **fields: object) -> None: ...


class SetUp(Enum):
    """Whether the heartbeat has an address, as the health answer says it."""

    SET_UP = "set up"
    NOT_SET_UP = "not set up"
    COULDNT_CHECK = "couldn't check"


@dataclass(frozen=True)
class _Address:
    host: str = field(repr=False)
    path: str = field(repr=False)


@dataclass(frozen=True)
class _None:
    """Why there's no address to send to. The reason holds none of what's placed."""

    set_up: SetUp
    reason: str


class Heartbeat:
    """`headers` name who sends it, and `log` writes that part's own log lines."""

    def __init__(
        self, placed: PlacedFile, outbound: Outbound, *, headers: Mapping[str, str], log: Logs
    ) -> None:
        self._placed = placed
        self._outbound = outbound
        self._headers = headers
        self._log = log
        self._said: _None | None = None

    def set_up(self) -> SetUp:
        found = self._address()
        return SetUp.SET_UP if isinstance(found, _Address) else found.set_up

    def beat(self, health: Result, body: str = "") -> bool:
        """Sends what `health`, the sending part's whole health, calls for, with `body` when it's
        given; whether Healthchecks took it."""
        address = self._address()
        if not isinstance(address, _Address):
            self._say_once(address)
            return False
        self._said = None
        if health.answer is Answer.COULDNT_CHECK:
            self._log("no heartbeat is sent: a check couldn't check", reason=health.reason)
            return False
        if health.answer is Answer.FAILED:
            self._log("the heartbeat says a check failed", reason=health.reason)
        return self._send(address, FAILURE if health.answer is Answer.FAILED else "", body)

    def _say_once(self, found: _None) -> None:
        """Logs why no beat is sent, once until it changes."""
        if found != self._said:
            answer = found.set_up.value
            self._log("no heartbeat is sent: its address", answer=answer, reason=found.reason)
        self._said = found

    def _address(self) -> _Address | _None:
        answer = self._placed.read()
        if answer.answer is Read.NOT_THERE:
            return _None(SetUp.NOT_SET_UP, "no file is placed for it")
        if answer.value is None:
            return _None(SetUp.COULDNT_CHECK, answer.reason)
        given = ADDRESS.fullmatch(answer.value.reveal())
        if given is None:
            return _None(SetUp.COULDNT_CHECK, NOT_AN_ADDRESS)
        return _Address(given["host"], given["path"])

    def _send(self, address: _Address, signal: str, body: str) -> bool:
        path = address.path + signal
        method = "POST" if body else "GET"
        try:
            reply = self._outbound.send(
                method,
                address.host,
                path,
                query=(),
                headers={**self._headers, **(TEXT if body else {})},
                permit=lambda *asked: asked == (method, address.host, path),
                credential=None,
                body=body.encode() if body else None,
                timeout=TIMEOUT,
                largest_body=LARGEST_REPLY,
            )
        except NoAnswer as error:
            # Not swallowed: logged, and the next beat sends again. A `NoAnswer` names an error's
            # type or a status, never the address.
            self._log("the heartbeat wasn't sent", reason=str(error))
            return False
        if reply.status != 200 or reply.body.strip() != TAKEN:
            self._log("the heartbeat wasn't taken", status=reply.status)
            return False
        return True
