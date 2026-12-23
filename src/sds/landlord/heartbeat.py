"""The landlord's heartbeat to the self-hosted Healthchecks, whose alerts reach the Warden when the
landlord can't send one itself. At each beat: success when every check passed, the failure signal
when one failed, and nothing when one couldn't check, since silence alerts too.

Its address is a secret, since whoever has it can send a false heartbeat. It's a file placed as the
landlord's other secrets are, read at each beat, whose whole text is the check's https ping address
with no query or closing slash. The address never appears in a log line, an error, or a reply. With
no file placed, nothing is sent, and the log and the health answer say it isn't set up.

A send that fails is logged, and the next beat sends again (rule 21). Healthchecks' reply is checked
(rule 30): it can answer 200 to an address it doesn't know, with a body that isn't `OK`.
"""

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Final

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.address_characters import HTTPS_SCHEME
from sds.identity_and_secrets.outbound import HOST, NoAnswer, Outbound, get_permit_for
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.identity_and_secrets.store import Read
from sds.landlord.logs import log

HEADERS: Final = {"User-Agent": "sds-landlord/1"}
ADDRESS: Final = re.compile(
    rf"{HTTPS_SCHEME}(?P<host>{HOST.pattern})(?P<path>(?:/[A-Za-z0-9_-]+)+)"
)
FAILURE: Final = "/fail"
TIMEOUT: Final = 10.0
TAKEN: Final = b"OK"
LARGEST_REPLY: Final = 1024
NOT_AN_ADDRESS: Final = "it isn't an https address of a host and a plain path"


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
    def __init__(self, placed: PlacedFile, outbound: Outbound) -> None:
        self._placed = placed
        self._outbound = outbound
        self._said: _None | None = None

    def set_up(self) -> SetUp:
        found = self._address()
        return SetUp.SET_UP if isinstance(found, _Address) else found.set_up

    def beat(self, health: Result) -> None:
        """Sends what `health`, the landlord's whole health, calls for."""
        address = self._address()
        if not isinstance(address, _Address):
            self._say_once(address)
            return
        self._said = None
        if health.answer is Answer.COULDNT_CHECK:
            log("no heartbeat is sent: a check couldn't check", reason=health.reason)
            return
        if health.answer is Answer.FAILED:
            log("the heartbeat says a check failed", reason=health.reason)
        self._send(address, FAILURE if health.answer is Answer.FAILED else "")

    def _say_once(self, found: _None) -> None:
        """Logs why no beat is sent, once until it changes."""
        if found != self._said:
            answer = found.set_up.value
            log("no heartbeat is sent: its address", answer=answer, reason=found.reason)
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

    def _send(self, address: _Address, signal: str) -> None:
        path = address.path + signal
        try:
            reply = self._outbound.send(
                "GET",
                address.host,
                path,
                query=(),
                headers=HEADERS,
                permit=get_permit_for(address.host, path),
                credential=None,
                body=None,
                timeout=TIMEOUT,
                largest_body=LARGEST_REPLY,
            )
        except NoAnswer as error:
            # Not swallowed: logged, and the next beat sends again. A `NoAnswer` names an error's
            # type or a status, never the address.
            log("the heartbeat wasn't sent", reason=str(error))
            return
        if reply.status != 200 or reply.body.strip() != TAKEN:
            log("the heartbeat wasn't taken", status=reply.status)
