"""The sign-ins Change Manager has started and the login service hasn't yet sent back. Each is kept
by the browser that began it, sealed in a cookie, and none is kept here, so no number of started
sign-ins can fill anything or shut a person out.

Each holds the `state` (RFC 6749 section 10.12), the `nonce` (OpenID Connect Core section 3.1.2.1),
and the PKCE verifier (RFC 7636), each of `RANDOM_BYTES` fresh random bytes, base64url: 43 of RFC
7636's unreserved characters; and the address the person returns to, in ASCII, which the sign-in's
routes check (`own_pages`). Sealed, they're a Fernet token, encrypted and authenticated, with the
time they were sealed, by the injected clock. One that was changed, that another key sealed, or
that's older than `OLDEST_SECONDS` doesn't open.

The key is random, made in memory with each `PendingSignIns` and held only there: never written,
logged, placed, or configured. So the client's sign-ins don't open as the Warden's, and a sign-in
begun before a restart doesn't open after it: the person starts again.

Nothing here remembers a used sign-in. Its one use rests on the callback, which clears the cookie
whatever its answer, and on the login service, which takes a code once. No `repr` holds a state,
nonce, verifier, address, or the key, and nothing here logs.
"""

import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from cryptography.fernet import Fernet, InvalidToken

# Long enough for a person to sign in at the login service; whether it's a setting is for step 6.
OLDEST_SECONDS: Final = 600
RANDOM_BYTES: Final = 32
# Between the parts of a sealed sign-in; no base64url text holds it, and the address, which may, is
# last.
_BETWEEN: Final = "."


@dataclass(frozen=True)
class Pending:
    """One sign-in waiting for the login service to send the person back."""

    state: str = field(repr=False)
    nonce: str = field(repr=False)
    verifier: str = field(repr=False)
    back: str = field(repr=False)


class PendingSignIns:
    """Begins sign-ins, and seals and opens them with a key of its own. Their age is by `clock`, a
    count of seconds that never goes back."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._sealer = Fernet(Fernet.generate_key())

    def __repr__(self) -> str:
        return "PendingSignIns()"

    def begin(self, back: str = "") -> Pending:
        """A new sign-in, whose person returns to `back`."""
        return Pending(
            state=secrets.token_urlsafe(RANDOM_BYTES),
            nonce=secrets.token_urlsafe(RANDOM_BYTES),
            verifier=secrets.token_urlsafe(RANDOM_BYTES),
            back=back,
        )

    def seal(self, pending: Pending) -> str:
        """`pending`, sealed now, as text a cookie holds with no quotes."""
        parts = _BETWEEN.join((pending.state, pending.nonce, pending.verifier, pending.back))
        sealed = self._sealer.encrypt_at_time(parts.encode("ascii"), int(self._clock()))
        return sealed.decode("ascii").rstrip("=")

    def opened(self, sealed: str) -> Pending | None:
        """The sign-in `sealed` holds, or None when this key didn't seal it as it is, or it's past
        its age."""
        if not sealed.isascii():
            return None
        padded = sealed + "=" * (-len(sealed) % 4)
        try:
            parts = self._sealer.decrypt_at_time(padded, OLDEST_SECONDS, int(self._clock()))
        except InvalidToken:
            # Not swallowed: None is the answer for a sign-in that doesn't open, and the finish
            # refuses it.
            return None
        state, nonce, verifier, back = parts.decode("ascii").split(_BETWEEN, 3)
        return Pending(state, nonce, verifier, back)
