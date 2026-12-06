"""The sessions of the people signed in to Change Manager, kept in memory in one process: all Change
Manager holds (HQ decisions D-106 and D-129).

A session holds a person's login token and when it ends, and nothing else. It ends at the token's
expiry or `LONGEST_SECONDS` after it began, whichever is earlier, by the injected clock, which gives
wall-clock epoch seconds as a token's `exp` does; at its end it's gone, with no leeway. Its id is
`ID_BYTES` fresh random bytes, base64url. One with less than a whole second left isn't begun, so a
session's cookie always has a `Max-Age` of one second or more. At `MOST`, after the ended ones are
dropped, a new session is refused and none is evicted.

Every session is lost when the process ends, and a second process holds none of the first's: each
person signs in again. No `repr` holds an id or a token, and nothing here logs.
"""

import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from sds.identity_and_secrets.values import SecretValue

# The most sessions held at once; its value, and whether it's a setting, is for step 6.
MOST: Final = 1000
# The longest a session lasts, whatever its token says; its value, and whether it's a setting, is
# for step 6, with the session's length.
LONGEST_SECONDS: Final = 12 * 60 * 60
ID_BYTES: Final = 32


@dataclass(frozen=True)
class _Session:
    token: SecretValue = field(repr=False)
    ends: float


class Sessions:
    """The sessions held, ended by `clock`, epoch seconds."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._held: dict[str, _Session] = {}
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return f"Sessions({len(self)} held)"

    def __len__(self) -> int:
        with self._lock:
            return len(self._held)

    def begin(self, token: SecretValue, expires_at: int) -> str | None:
        """A new session's id, holding `token` until it ends; or None at `MOST`, once the ended
        ones are dropped, or when it would have less than a whole second left."""
        with self._lock:
            now = self._clock()
            self._drop_ended(now)
            ends = min(expires_at, now + LONGEST_SECONDS)
            if len(self._held) >= MOST or ends - now < 1:
                return None
            session_id = secrets.token_urlsafe(ID_BYTES)
            self._held[session_id] = _Session(token, ends)
            return session_id

    def token_of(self, session_id: object) -> SecretValue | None:
        """The token of the session `session_id` names, or None for no such session, or one at
        or past its end."""
        held = self._held_now(session_id)
        return None if held is None else held[0].token

    def seconds_left(self, session_id: object) -> int | None:
        """The whole seconds before the session `session_id` names ends, or None for no such
        session, or one at or past its end."""
        held = self._held_now(session_id)
        return None if held is None else int(held[0].ends - held[1])

    def end(self, session_id: object) -> None:
        """Ends the session `session_id` names, if one is held."""
        if type(session_id) is not str:
            return
        with self._lock:
            self._held.pop(session_id, None)

    def _held_now(self, session_id: object) -> tuple[_Session, float] | None:
        if type(session_id) is not str:
            return None
        with self._lock:
            now = self._clock()
            held = self._held.get(session_id)
            if held is None or now >= held.ends:
                return None
            return held, now

    def _drop_ended(self, now: float) -> None:
        for session_id in [one for one, held in self._held.items() if now >= held.ends]:
            del self._held[session_id]
