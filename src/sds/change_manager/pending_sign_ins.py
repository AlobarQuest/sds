"""The sign-ins Change Manager has started and the login service hasn't yet sent back, kept in
memory and keyed by their `state` (RFC 6749 section 10.12).

Each holds the `state`, the `nonce` (OpenID Connect Core section 3.1.2.1), and the PKCE verifier
(RFC 7636), each of `RANDOM_BYTES` fresh random bytes, base64url: 43 of RFC 7636's unreserved
characters. Each is used once: taking it removes it. One older than `OLDEST_SECONDS`, by the
injected clock, is dropped and never given out. At `MOST`, after the old ones are dropped, a new
sign-in is refused and none is evicted, so a flood of starts can't cancel a person's sign-in
midway. No `repr` holds a state, nonce, or verifier, and nothing here logs.
"""

import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

# Long enough for a person to sign in at the login service; whether it's a setting is for step 6.
OLDEST_SECONDS: Final = 600.0
# The most sign-ins waiting at once; whether it's a setting is for step 6.
MOST: Final = 1000
RANDOM_BYTES: Final = 32


@dataclass(frozen=True)
class Pending:
    """One sign-in waiting for the login service to send the person back."""

    state: str = field(repr=False)
    nonce: str = field(repr=False)
    verifier: str = field(repr=False)
    started: float


class PendingSignIns:
    """The waiting sign-ins, aged by `clock`, a count of seconds that never goes back."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._waiting: dict[str, Pending] = {}
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return f"PendingSignIns({len(self)} waiting)"

    def __len__(self) -> int:
        return len(self._waiting)

    def begin(self) -> Pending | None:
        """A new sign-in, now waiting; or None at `MOST`, once the old ones are dropped."""
        with self._lock:
            now = self._clock()
            self._drop_old(now)
            if len(self._waiting) >= MOST:
                return None
            begun = Pending(
                state=secrets.token_urlsafe(RANDOM_BYTES),
                nonce=secrets.token_urlsafe(RANDOM_BYTES),
                verifier=secrets.token_urlsafe(RANDOM_BYTES),
                started=now,
            )
            self._waiting[begun.state] = begun
            return begun

    def take(self, state: object) -> Pending | None:
        """The sign-in waiting for `state`, which is no longer waiting; or None for no such sign-in,
        or one past its age."""
        if type(state) is not str:
            return None
        with self._lock:
            now = self._clock()
            self._drop_old(now)
            return self._waiting.pop(state, None)

    def _drop_old(self, now: float) -> None:
        for state in [state for state, one in self._waiting.items() if self._is_old(one, now)]:
            del self._waiting[state]

    @staticmethod
    def _is_old(pending: Pending, now: float) -> bool:
        return now - pending.started > OLDEST_SECONDS
